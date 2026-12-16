import json
import logging
import time
from typing import Any

from backend.agents.llm import estimate_cost_usd, get_provider
from backend.config import settings
from backend.services.tracing import get_trace, mark_fallback

logger = logging.getLogger(__name__)

_client = None


def get_client():
    """Return a process-wide google-genai client, or None when no API key is configured.

    Used by the Copilot and the embedding-based similarity service. The six
    investigation agents go through ``backend.agents.llm`` providers instead, so their
    calls can be traced, priced and replaced by a scripted fake in tests.
    """
    global _client
    if not settings.GEMINI_API_KEY:
        return None
    if _client is None:
        from google import genai

        _client = genai.Client(api_key=settings.GEMINI_API_KEY)
    return _client


class BaseAgent:
    """Base class for the six Tracewell investigation agents.

    Every LLM path has a deterministic fallback. When no provider is configured, or a
    call fails, or the output cannot be used, the agent records a fallback in the
    active trace and its rule-based engine produces the result. Each call is recorded
    with tokens, latency, cost and outcome so the eval runner can score it.
    """

    def __init__(self, agent_name: str, system_prompt: str):
        self.agent_name = agent_name
        self.system_prompt = system_prompt
        self.provider = get_provider()
        if self.provider is None:
            logger.debug(f"{agent_name}: no LLM provider, deterministic mode")

    @property
    def llm_enabled(self) -> bool:
        return self.provider is not None

    def _record(self, outcome: str, started: float, result=None, error: Exception | None = None,
                json_mode: bool = True) -> None:
        trace = get_trace()
        if trace is None:
            return
        record: dict[str, Any] = {
            "agent": self.agent_name,
            "provider": getattr(self.provider, "name", None),
            "model": getattr(self.provider, "model", None),
            "json_mode": json_mode,
            "outcome": outcome,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "input_tokens": 0,
            "output_tokens": 0,
            "tokens_estimated": False,
            "cost_usd": 0.0,
        }
        if result is not None:
            record["input_tokens"] = result.input_tokens
            record["output_tokens"] = result.output_tokens
            record["tokens_estimated"] = result.tokens_estimated
            record["cost_usd"] = estimate_cost_usd(result.model, result.input_tokens, result.output_tokens)
        if error is not None:
            record["error"] = f"{type(error).__name__}: {str(error)[:200]}"
        trace.record_llm_call(record)

    async def query_llm(self, prompt: str) -> str:
        """Free-form text. Returns a mock payload when no model is available."""
        if self.provider is None:
            mark_fallback("no_llm_configured")
            return self._mock_response(prompt)
        started = time.perf_counter()
        try:
            result = await self.provider.generate(self.agent_name, self.system_prompt, prompt, False)
        except Exception as e:  # noqa: BLE001 - never let an LLM hiccup kill an investigation
            logger.error(f"{self.agent_name} LLM error: {e}")
            self._record("error", started, error=e, json_mode=False)
            mark_fallback("llm_error")
            return self._mock_response(prompt)
        self._record("ok", started, result=result, json_mode=False)
        return result.text

    async def query_llm_json(self, prompt: str) -> dict[str, Any]:
        """Structured JSON output. On any failure returns a dict with ``parse_error``
        (or ``mode: mock``) and marks a fallback for the current step."""
        if self.provider is None:
            mark_fallback("no_llm_configured")
            return {"mode": "mock", "agent": self.agent_name}
        started = time.perf_counter()
        try:
            result = await self.provider.generate(self.agent_name, self.system_prompt, prompt, True)
        except Exception as e:  # noqa: BLE001
            logger.error(f"{self.agent_name} LLM error: {e}")
            self._record("error", started, error=e)
            mark_fallback("llm_error")
            return {"parse_error": True, "error": "llm_unavailable"}
        try:
            parsed = json.loads(result.text or "{}")
            if not isinstance(parsed, dict):
                raise ValueError("JSON root is not an object")
        except (json.JSONDecodeError, ValueError):
            logger.warning(f"{self.agent_name}: LLM returned unusable JSON")
            self._record("parse_error", started, result=result)
            mark_fallback("llm_parse_error")
            return {"parse_error": True}
        self._record("ok", started, result=result)
        return parsed

    def _mock_response(self, prompt: str) -> str:
        return json.dumps({
            "agent": self.agent_name,
            "mode": "mock",
            "message": f"No LLM configured for {self.agent_name}; deterministic analysis only.",
        })
