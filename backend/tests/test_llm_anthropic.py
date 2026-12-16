"""Anthropic provider: request shape, JSON handling, refusals, token and cost accounting,
and provider selection. The SDK client is replaced by a fake, so no network is used."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from backend.agents import llm
from backend.agents.base import BaseAgent
from backend.agents.llm import (
    AnthropicProvider, LLMRefusal, estimate_cost_usd, extract_json_text, use_provider,
)
from backend.config import settings
from backend.services.tracing import start_trace, traced_node


def _response(text="{}", stop_reason="end_turn", model="claude-opus-5-5", in_tok=1000, out_tok=200):
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category="cyber") if stop_reason == "refusal" else None,
        model=model,
        usage=SimpleNamespace(input_tokens=in_tok, output_tokens=out_tok,
                              cache_creation_input_tokens=0, cache_read_input_tokens=0),
    )


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def _provider(response, **kw):
    p = AnthropicProvider("test-key", "claude-opus-5-5", effort="low", **kw)
    fake = FakeMessages(response)
    p._client = SimpleNamespace(messages=fake, beta=SimpleNamespace(messages=fake))
    return p, fake


def test_request_shape_with_fallbacks_and_effort():
    p, fake = _provider(_response('{"summary": "ok"}'))
    result = asyncio.run(p.generate("ResearchAgent", "SYS", "PROMPT", True))
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["output_config"] == {"effort": "low"}
    assert call["betas"] == [AnthropicProvider.FALLBACK_BETA] and call["fallbacks"] == "default"
    assert call["system"].startswith("SYS") and "JSON object" in call["system"]
    assert call["messages"] == [{"role": "user", "content": "PROMPT"}]
    assert "temperature" not in call and "thinking" not in call
    assert json.loads(result.text) == {"summary": "ok"}
    assert (result.input_tokens, result.output_tokens, result.tokens_estimated) == (1000, 200, False)


def test_without_fallbacks_uses_plain_messages_and_free_text_mode():
    p, fake = _provider(_response("plain words"), use_fallbacks=False)
    result = asyncio.run(p.generate("SARAgent", "SYS", "P", False))
    assert "betas" not in fake.calls[0] and "fallbacks" not in fake.calls[0]
    assert fake.calls[0]["system"] == "SYS"
    assert result.text == "plain words"


def test_refusal_raises():
    p, _ = _provider(_response("", stop_reason="refusal"))
    with pytest.raises(LLMRefusal):
        asyncio.run(p.generate("ResearchAgent", "SYS", "P", True))


@pytest.mark.parametrize("raw,expected", [
    ('{"a": 1}', '{"a": 1}'),
    ('```json\n{"a": 1}\n```', '{"a": 1}'),
    ('Here it is:\n{"a": {"b": 2}}\nDone.', '{"a": {"b": 2}}'),
    ("no json here", "no json here"),
])
def test_extract_json_text(raw, expected):
    assert extract_json_text(raw) == expected


def test_claude_pricing():
    assert estimate_cost_usd("claude-opus-5-5", 1_000_000, 0) == 4.0
    assert estimate_cost_usd("claude-opus-5-5", 0, 1_000_000) == 20.0
    assert estimate_cost_usd("claude-sonnet-5-5", 10_000, 2_000) == round((10_000 * 2 + 2_000 * 10) / 1e6, 6)
    assert estimate_cost_usd("claude-sonnet-4-6-20260101", 1_000_000, 0) == 3.0
    assert estimate_cost_usd("unknown-model", 10, 10) is None


def test_agent_records_claude_cost_in_trace():
    p, _ = _provider(_response('{"summary": "fine"}', in_tok=2000, out_tok=500))

    class Agent(BaseAgent):
        pass

    async def go():
        with use_provider(p):
            agent = Agent("ResearchAgent", "SYS")
            with start_trace() as trace:
                async def node(state):
                    return {"out": await agent.query_llm_json("P")}
                out = await traced_node("research", node)({})
        return out, trace.to_dict()

    out, trace = asyncio.run(go())
    assert out["out"] == {"summary": "fine"}
    call = trace["steps"][0]["llm_calls"][0]
    assert call["provider"] == "anthropic" and call["outcome"] == "ok"
    assert call["cost_usd"] == round((2000 * 4 + 500 * 20) / 1e6, 6)
    assert trace["steps"][0]["fallback"] is False


def test_provider_selection(monkeypatch):
    monkeypatch.setattr(llm, "_default_provider", None)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.setattr(settings, "LLM_PROVIDER", "anthropic")
    assert llm.build_default_provider() is None, "no key: deterministic mode"
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    p = llm.build_default_provider()
    assert isinstance(p, AnthropicProvider) and p.model == settings.ANTHROPIC_MODEL
    monkeypatch.setattr(settings, "LLM_PROVIDER", "none")
    assert llm.build_default_provider() is None
    monkeypatch.setattr(settings, "LLM_PROVIDER", "gemini")
    assert llm.build_default_provider() is None, "gemini selected but no Gemini key"


def test_claude_is_the_default_provider():
    from backend.config import Settings

    assert Settings.model_fields["LLM_PROVIDER"].default == "anthropic"
