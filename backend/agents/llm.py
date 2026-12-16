"""LLM providers behind one small interface.

Agents never call a vendor SDK directly. They ask ``get_provider()`` for the active
provider, which is one of:

* ``GeminiProvider``: the real model (google-genai), used when GEMINI_API_KEY is set.
* ``ScriptedProvider``: a deterministic fake for tests and pipeline checks. It returns
  canned or computed responses per agent and can inject failures, so the eval runner,
  trace capture and fallback paths can be verified without a paid call.
* ``None``: no model configured. Every agent then runs its deterministic fallback.

The eval runner overrides the provider for one run with ``use_provider()``.
"""
from __future__ import annotations

import asyncio
import json
import random
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Callable, Protocol

from backend.config import settings

# USD per 1M tokens (input, output). Thinking tokens are billed as output on Gemini 2.5.
# Check https://ai.google.dev/gemini-api/docs/pricing before quoting a cost; these are
# list prices for the paid tier and change over time.
PRICING_USD_PER_M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.00),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = PRICING_USD_PER_M.get(model)
    if price is None:
        return None
    return round((input_tokens * price[0] + output_tokens * price[1]) / 1_000_000, 6)


def estimate_tokens(text: str) -> int:
    """Rough token estimate (about 4 characters per token for English and JSON)."""
    return max(1, len(text) // 4) if text else 0


@dataclass
class LLMResult:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    tokens_estimated: bool = False


class LLMProvider(Protocol):
    name: str
    model: str

    async def generate(self, agent: str, system: str, prompt: str, json_mode: bool) -> LLMResult: ...


class GeminiProvider:
    """Real Gemini calls with a process-wide concurrency cap and retry on 429/503."""

    name = "gemini"

    def __init__(self, api_key: str, model: str):
        from google import genai

        self.model = model
        self._client = genai.Client(api_key=api_key)
        self._semaphore = asyncio.Semaphore(max(1, settings.LLM_MAX_CONCURRENCY))

    async def generate(self, agent: str, system: str, prompt: str, json_mode: bool) -> LLMResult:
        from google.genai import errors as genai_errors
        from google.genai import types

        cfg = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.2,
            **({"response_mime_type": "application/json"} if json_mode else {}),
        )
        attempts = max(1, settings.LLM_MAX_RETRIES)
        last_err: Exception | None = None
        for attempt in range(attempts):
            try:
                async with self._semaphore:
                    response = await self._client.aio.models.generate_content(
                        model=self.model, contents=prompt, config=cfg,
                    )
                usage = getattr(response, "usage_metadata", None)
                in_tok = getattr(usage, "prompt_token_count", None) or 0
                out_tok = (getattr(usage, "candidates_token_count", None) or 0) + (
                    getattr(usage, "thoughts_token_count", None) or 0
                )
                text = response.text or ""
                estimated = usage is None
                if estimated:
                    in_tok, out_tok = estimate_tokens(system + prompt), estimate_tokens(text)
                return LLMResult(text, in_tok, out_tok, self.model, tokens_estimated=estimated)
            except genai_errors.APIError as e:
                last_err = e
                code = getattr(e, "code", None)
                if code in (429, 503) and attempt < attempts - 1:
                    await asyncio.sleep(min(2 ** attempt + random.uniform(0, 1), 30))
                    continue
                raise
        raise last_err if last_err else RuntimeError("LLM call failed")


Responder = Callable[[str, str], str]  # (agent_name, prompt) -> response text


def _default_responses() -> dict[str, Responder]:
    """Well-formed canned outputs, one per agent. They carry no case-specific judgement:
    risk_assessment returns no score, so the deterministic scorer always decides the
    disposition in scripted runs. That keeps scripted results a pipeline check only."""
    return {
        "ResearchAgent": lambda a, p: json.dumps({
            "summary": "Scripted research summary.", "adverse_media": [], "corporate_links": [],
        }),
        "DocumentAgent": lambda a, p: json.dumps({
            "summary": "Scripted document review.", "anomalies": [],
        }),
        "RegulatoryAgent": lambda a, p: json.dumps({
            "summary": "Scripted regulatory review.", "reporting_obligations": [],
        }),
        "NetworkAnalysisAgent": lambda a, p: json.dumps({
            "narrative": "Scripted network narrative.", "key_findings": [], "risk_indicators": [],
        }),
        "RiskAssessmentAgent": lambda a, p: json.dumps({
            "summary": "Scripted assessment without a score.",
        }),
        "SARAgent": lambda a, p: json.dumps({
            "narrative": "Scripted SAR narrative.", "subject_info": {}, "activity_description": "",
        }),
    }


class ScriptedProvider:
    """Deterministic fake LLM. No network, no cost.

    ``responses`` maps an agent name to a string, a callable ``(agent, prompt) -> str``,
    or an Exception instance to raise. ``fail_agents`` forces an exception for the named
    agents, which exercises the deterministic fallback path. Token counts are estimated
    from text length and flagged as estimates; cost is priced as ``price_as``.
    """

    name = "scripted"

    def __init__(
        self,
        responses: dict[str, str | Responder | Exception] | None = None,
        fail_agents: set[str] | None = None,
        price_as: str = "gemini-2.5-flash",
    ):
        self.model = price_as
        self._responses: dict[str, str | Responder | Exception] = dict(_default_responses())
        self._responses.update(responses or {})
        self._fail = set(fail_agents or ())
        self.calls: list[dict] = []

    async def generate(self, agent: str, system: str, prompt: str, json_mode: bool) -> LLMResult:
        self.calls.append({"agent": agent, "json_mode": json_mode, "prompt_chars": len(prompt)})
        if agent in self._fail:
            raise RuntimeError(f"scripted failure for {agent}")
        spec = self._responses.get(agent, "{}")
        if isinstance(spec, Exception):
            raise spec
        text = spec(agent, prompt) if callable(spec) else spec
        return LLMResult(
            text=text,
            input_tokens=estimate_tokens(system + prompt),
            output_tokens=estimate_tokens(text),
            model=self.model,
            tokens_estimated=True,
        )


_UNSET = object()
_provider_override: ContextVar[object] = ContextVar("sentinel_llm_provider", default=_UNSET)
_default_provider: GeminiProvider | None = None


def get_provider() -> LLMProvider | None:
    override = _provider_override.get()
    if override is not _UNSET:
        return override  # type: ignore[return-value]
    global _default_provider
    if not settings.GEMINI_API_KEY:
        return None
    if _default_provider is None:
        _default_provider = GeminiProvider(settings.GEMINI_API_KEY, settings.GEMINI_MODEL)
    return _default_provider


@contextmanager
def use_provider(provider: LLMProvider | None):
    """Force a provider (or None for deterministic-only) within the block."""
    token = _provider_override.set(provider)
    try:
        yield provider
    finally:
        _provider_override.reset(token)
