"""LLM providers behind one small interface.

Agents never call a vendor SDK directly. They ask ``get_provider()`` for the active
provider, which is one of:

* ``AnthropicProvider``: Claude through the official ``anthropic`` SDK. The default:
  used when LLM_PROVIDER is ``anthropic`` (the default) and ANTHROPIC_API_KEY is set.
* ``GeminiProvider``: Gemini (google-genai), used when LLM_PROVIDER is ``gemini`` and
  GEMINI_API_KEY is set.
* ``ScriptedProvider``: a deterministic fake for tests and pipeline checks. It returns
  canned or computed responses per agent and can inject failures, so the eval runner,
  trace capture and fallback paths can be verified without a paid call.
* ``None``: no model configured (LLM_PROVIDER is ``none`` or the selected provider has
  no key). Every agent then runs its deterministic fallback.

The eval runner overrides the provider for one run with ``use_provider()``.
"""
from __future__ import annotations

import asyncio
import json
import random
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Awaitable, Callable, Protocol

from backend.config import settings

# USD per 1M tokens (input, output), list prices. Thinking tokens are billed as output
# on both vendors and are included in the output counts the APIs report. Prices change:
# check https://platform.claude.com/docs/en/about-claude/pricing and
# https://ai.google.dev/gemini-api/docs/pricing before quoting a cost.
PRICING_USD_PER_M: dict[str, tuple[float, float]] = {
    # Anthropic first-party API rates (Claude Haiku 5.5: prompts up to 100K tokens).
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.00, 5.00),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.00),
}


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = PRICING_USD_PER_M.get(model)
    if price is None and model:
        # Dated or suffixed ids (for example "claude-sonnet-4-6-20260101") price as
        # their longest known prefix.
        matches = [k for k in PRICING_USD_PER_M if model.startswith(k + "-")]
        if matches:
            price = PRICING_USD_PER_M[max(matches, key=len)]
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


JSON_INSTRUCTION = (
    "\n\nReturn exactly one JSON object and nothing else: no prose before or after it "
    "and no markdown code fences."
)


class LLMRefusal(RuntimeError):
    """The model declined the request (stop_reason ``refusal``)."""


def extract_json_text(text: str) -> str:
    """Return the JSON object inside a model reply. Strips markdown code fences and any
    prose around the outermost braces; returns the input unchanged when no object is
    found, so the caller's parser reports the failure."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
        t = t.strip()
    if t.startswith("{"):
        return t
    start, end = t.find("{"), t.rfind("}")
    if start != -1 and end > start:
        return t[start:end + 1]
    return t


class AnthropicProvider:
    """Claude through the official SDK (``anthropic.AsyncAnthropic``).

    * Thinking: left to the model's default (adaptive on current models); depth is set
      with ``output_config.effort`` (ANTHROPIC_EFFORT).
    * JSON mode: the agents' system prompts already ask for JSON; this adds a one-line
      instruction and strips code fences before the agent parses the reply.
    * Refusals: the server-side fallback beta (``fallbacks: "default"``) is on by
      default, so a policy decline is re-run on a fallback model in the same call. A
      refusal that survives it raises ``LLMRefusal`` and the agent uses its rule path.
    * Retries on 429, 5xx and connection errors are left to the SDK (``max_retries``).
    * Cost is priced from ``response.model``, the model that served the reply.
    """

    name = "anthropic"
    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, api_key: str, model: str, effort: str | None = None,
                 max_tokens: int | None = None, use_fallbacks: bool | None = None):
        from anthropic import AsyncAnthropic

        self.model = model
        self.effort = effort if effort is not None else settings.ANTHROPIC_EFFORT
        self.max_tokens = max_tokens or settings.ANTHROPIC_MAX_TOKENS
        self.use_fallbacks = settings.ANTHROPIC_FALLBACKS if use_fallbacks is None else use_fallbacks
        self._client = AsyncAnthropic(api_key=api_key, max_retries=max(0, settings.LLM_MAX_RETRIES))
        self._semaphore = asyncio.Semaphore(max(1, settings.LLM_MAX_CONCURRENCY))

    async def generate(self, agent: str, system: str, prompt: str, json_mode: bool) -> LLMResult:
        kwargs: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system + (JSON_INSTRUCTION if json_mode else ""),
            "messages": [{"role": "user", "content": prompt}],
        }
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        response = await self._create(**kwargs)
        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            raise LLMRefusal(f"model declined (category={getattr(details, 'category', None)})")
        text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
        if json_mode:
            text = extract_json_text(text)
        usage = response.usage
        in_tok = (usage.input_tokens or 0) + (getattr(usage, "cache_creation_input_tokens", None) or 0) + (
            getattr(usage, "cache_read_input_tokens", None) or 0
        )
        out_tok = usage.output_tokens or 0
        return LLMResult(text, in_tok, out_tok, response.model or self.model)

    async def _create(self, **kwargs):
        async with self._semaphore:
            if self.use_fallbacks:
                return await self._client.beta.messages.create(
                    betas=[self.FALLBACK_BETA], fallbacks="default", **kwargs,
                )
            return await self._client.messages.create(**kwargs)

    async def run_tool_loop(
        self,
        system: str,
        messages: list[dict],
        tools: list[dict],
        execute: Callable[[str, dict], Awaitable[object]],
        max_turns: int = 5,
        max_tokens: int = 4096,
    ) -> dict:
        """Manual tool-use loop for the Copilot.

        ``tools`` are Anthropic tool definitions (name, description, input_schema).
        ``execute(name, args)`` runs one tool and returns a JSON-serialisable result.
        Each assistant turn is appended unchanged (thinking blocks included), and all
        tool results of a turn go back in one user message. Returns the final text,
        token usage, cost and the stop reason.
        """
        convo = list(messages)
        in_tok = out_tok = 0
        cost = 0.0
        served_by = self.model
        for _ in range(max_turns):
            kwargs: dict = {
                "model": self.model, "max_tokens": max_tokens, "system": system,
                "messages": convo, "tools": tools,
            }
            if self.effort:
                kwargs["output_config"] = {"effort": self.effort}
            response = await self._create(**kwargs)
            served_by = response.model or self.model
            u = response.usage
            call_in = (u.input_tokens or 0) + (getattr(u, "cache_creation_input_tokens", None) or 0) + (
                getattr(u, "cache_read_input_tokens", None) or 0)
            in_tok += call_in
            out_tok += u.output_tokens or 0
            cost += estimate_cost_usd(served_by, call_in, u.output_tokens or 0) or 0.0
            if response.stop_reason == "refusal":
                raise LLMRefusal("model declined the Copilot request")
            tool_uses = [b for b in response.content if getattr(b, "type", None) == "tool_use"]
            if response.stop_reason != "tool_use" or not tool_uses:
                text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
                return {"text": text, "input_tokens": in_tok, "output_tokens": out_tok,
                        "cost_usd": round(cost, 6), "model": served_by, "stop_reason": response.stop_reason}
            convo.append({"role": "assistant", "content": response.content})
            results = []
            for block in tool_uses:
                try:
                    output = await execute(block.name, dict(block.input or {}))
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": json.dumps(output, default=str)})
                except Exception as e:  # noqa: BLE001 - report the failure to the model
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": f"{type(e).__name__}: {e}", "is_error": True})
            convo.append({"role": "user", "content": results})
        return {"text": "", "input_tokens": in_tok, "output_tokens": out_tok,
                "cost_usd": round(cost, 6), "model": served_by, "stop_reason": "max_turns"}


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
        price_as: str = "claude-sonnet-5-5",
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
_provider_override: ContextVar[object] = ContextVar("tracewell_llm_provider", default=_UNSET)
_default_provider: LLMProvider | None = None


def build_default_provider() -> LLMProvider | None:
    """Build the provider named by LLM_PROVIDER, or None when it has no key."""
    choice = (settings.LLM_PROVIDER or "none").strip().lower()
    if choice == "anthropic" and settings.ANTHROPIC_API_KEY:
        return AnthropicProvider(settings.ANTHROPIC_API_KEY, settings.ANTHROPIC_MODEL)
    if choice == "gemini" and settings.GEMINI_API_KEY:
        return GeminiProvider(settings.GEMINI_API_KEY, settings.GEMINI_MODEL)
    return None


def get_provider() -> LLMProvider | None:
    override = _provider_override.get()
    if override is not _UNSET:
        return override  # type: ignore[return-value]
    global _default_provider
    if _default_provider is None:
        _default_provider = build_default_provider()
    return _default_provider


@contextmanager
def use_provider(provider: LLMProvider | None):
    """Force a provider (or None for deterministic-only) within the block."""
    token = _provider_override.set(provider)
    try:
        yield provider
    finally:
        _provider_override.reset(token)
