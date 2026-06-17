import json
import logging
from typing import Any

from google import genai
from google.genai import types
from google.genai import errors as genai_errors

from backend.config import settings

logger = logging.getLogger(__name__)

# A single shared client is reused across all agents (the SDK client is thread-safe
# and holds connection pools — creating one per agent per investigation is wasteful).
_client: genai.Client | None = None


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

    Uses the current google-genai SDK. Agents degrade gracefully: when no API key
    is set (or a call fails) they fall back to mock output, and every concrete agent
    additionally carries a deterministic rule-based engine so investigations remain
    fully functional and explainable without the LLM.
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

    async def query_llm(self, prompt: str) -> str:
        """Query the LLM for free-form text. Falls back to mock on error/no-key."""
        if self.client is None:
            return self._mock_response(prompt)
        try:
            response = await self.client.aio.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=self.system_prompt,
                    temperature=0.2,
                ),
            )
            return response.text or ""
        except genai_errors.APIError as e:
            logger.error(f"{self.agent_name} Gemini API error: {e}")
            return self._mock_response(prompt)
        except Exception as e:  # noqa: BLE001 - never let an LLM hiccup kill an investigation
            logger.error(f"{self.agent_name} unexpected LLM error: {e}")
            return self._mock_response(prompt)

    async def query_llm_json(self, prompt: str) -> dict[str, Any]:
        """Query the LLM with native JSON response mode for robust structured output."""
        if self.client is None:
            return {"mode": "mock", "agent": self.agent_name}
        try:
            response = await self.client.aio.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=self.system_prompt,
                    temperature=0.2,
                    response_mime_type="application/json",
                ),
            )
            raw = response.text or "{}"
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning(f"{self.agent_name}: LLM returned non-JSON despite JSON mode")
            return {"parse_error": True}
        except genai_errors.APIError as e:
            logger.error(f"{self.agent_name} Gemini API error: {e}")
            return {"parse_error": True, "error": "llm_unavailable"}
        except Exception as e:  # noqa: BLE001
            logger.error(f"{self.agent_name} unexpected LLM error: {e}")
            return {"parse_error": True, "error": "llm_unavailable"}

    def _mock_response(self, prompt: str) -> str:
        """Return a mock response when no API key is configured."""
        return json.dumps({
            "agent": self.agent_name,
            "mode": "mock",
            "message": f"Mock response from {self.agent_name}. Configure GEMINI_API_KEY for real analysis.",
        })
