import asyncio
import json
import logging
import random
from typing import Any

from google import genai
from google.genai import types
from google.genai import errors as genai_errors

from backend.config import settings

logger = logging.getLogger(__name__)

# A single shared client is reused across all agents (the SDK client is thread-safe
# and holds connection pools — creating one per agent per investigation is wasteful).
_client: genai.Client | None = None

# The 4 investigation agents fan out in parallel and would otherwise hit Gemini's
# per-minute rate limit simultaneously. A process-wide semaphore caps in-flight LLM
# calls so a single investigation stays under the RPM ceiling without serialising the
# whole graph. Tunable via LLM_MAX_CONCURRENCY.
_llm_semaphore = asyncio.Semaphore(max(1, settings.LLM_MAX_CONCURRENCY))


def get_client() -> genai.Client | None:
    """Return a process-wide Gemini client, or None when no API key is configured."""
    global _client
    if not settings.GEMINI_API_KEY:
        return None
    if _client is None:
        _client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _client


class BaseAgent:
    """Base class for all SENTINEL AI agents.

    Uses the current google-genai SDK with a shared concurrency cap and retry/backoff
    on rate limits, so a parallel multi-agent investigation reliably completes on real
    AI. Agents still degrade gracefully: when no API key is set (or a call ultimately
    fails) they fall back, and every concrete agent additionally carries a deterministic
    rule-based engine so investigations stay fully functional and explainable.
    """

    def __init__(self, agent_name: str, system_prompt: str):
        self.agent_name = agent_name
        self.system_prompt = system_prompt
        self.client = get_client()
        if self.client is None:
            logger.warning(f"{agent_name}: No GEMINI_API_KEY set, using mock mode")

    @property
    def llm_enabled(self) -> bool:
        return self.client is not None

    async def _generate(self, prompt: str, json_mode: bool) -> str:
        """Single resilient LLM call: concurrency-capped + retry with exponential
        backoff and jitter on transient rate-limit / server errors. Raises on
        terminal failure so callers can fall back."""
        cfg = types.GenerateContentConfig(
            system_instruction=self.system_prompt,
            temperature=0.2,
            **({"response_mime_type": "application/json"} if json_mode else {}),
        )
        attempts = max(1, settings.LLM_MAX_RETRIES)
        last_err: Exception | None = None
        for attempt in range(attempts):
            try:
                async with _llm_semaphore:
                    response = await self.client.aio.models.generate_content(
                        model=settings.GEMINI_MODEL, contents=prompt, config=cfg,
                    )
                return response.text or ""
            except genai_errors.APIError as e:
                last_err = e
                # 429 (rate limit) and 503 (overloaded) are transient — back off and retry.
                code = getattr(e, "code", None)
                if code in (429, 503) and attempt < attempts - 1:
                    delay = min(2 ** attempt + random.uniform(0, 1), 30)
                    logger.warning(
                        f"{self.agent_name}: Gemini {code}, retry {attempt + 1}/{attempts} in {delay:.1f}s"
                    )
                    await asyncio.sleep(delay)
                    continue
                raise
        raise last_err if last_err else RuntimeError("LLM call failed")

    async def query_llm(self, prompt: str) -> str:
        """Query the LLM for free-form text. Falls back to mock on terminal error/no-key."""
        if self.client is None:
            return self._mock_response(prompt)
        try:
            return await self._generate(prompt, json_mode=False)
        except Exception as e:  # noqa: BLE001 - never let an LLM hiccup kill an investigation
            logger.error(f"{self.agent_name} LLM error (after retries): {e}")
            return self._mock_response(prompt)

    async def query_llm_json(self, prompt: str) -> dict[str, Any]:
        """Query the LLM with native JSON response mode for robust structured output."""
        if self.client is None:
            return {"mode": "mock", "agent": self.agent_name}
        try:
            raw = await self._generate(prompt, json_mode=True)
            return json.loads(raw or "{}")
        except json.JSONDecodeError:
            logger.warning(f"{self.agent_name}: LLM returned non-JSON despite JSON mode")
            return {"parse_error": True}
        except Exception as e:  # noqa: BLE001
            logger.error(f"{self.agent_name} LLM error (after retries): {e}")
            return {"parse_error": True, "error": "llm_unavailable"}

    def _mock_response(self, prompt: str) -> str:
        """Return a mock response when no API key is configured."""
        return json.dumps({
            "agent": self.agent_name,
            "mode": "mock",
            "message": f"Mock response from {self.agent_name}. Configure GEMINI_API_KEY for real analysis.",
        })
