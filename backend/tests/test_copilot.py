"""Copilot: Claude tool loop through the provider layer, and graceful degradation."""
import asyncio
from types import SimpleNamespace

from backend.agents.llm import AnthropicProvider, use_provider
from backend.services import copilot, similarity


def _usage(i=100, o=50):
    return SimpleNamespace(input_tokens=i, output_tokens=o, cache_creation_input_tokens=0, cache_read_input_tokens=0)


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.responses.pop(0)


def _claude(responses):
    p = AnthropicProvider("test-key", "claude-sonnet-5-5", effort="low")
    fake = FakeMessages(responses)
    p._client = SimpleNamespace(messages=fake, beta=SimpleNamespace(messages=fake))
    return p, fake


def test_claude_tool_loop_answers_from_tool_results(monkeypatch):
    async def overview(db, **_):
        return {"total_investigations": 7, "sar_reports": 2}

    monkeypatch.setitem(copilot.TOOLS, "compliance_overview", overview)
    tool_turn = SimpleNamespace(
        stop_reason="tool_use", model="claude-sonnet-5-5", usage=_usage(),
        content=[SimpleNamespace(type="thinking", thinking=""),
                 SimpleNamespace(type="tool_use", id="tu_1", name="compliance_overview", input={})],
    )
    final_turn = SimpleNamespace(
        stop_reason="end_turn", model="claude-sonnet-5-5", usage=_usage(300, 40),
        content=[SimpleNamespace(type="text", text="There are 7 investigations and 2 SARs.")],
    )
    provider, fake = _claude([tool_turn, final_turn])
    with use_provider(provider):
        out = asyncio.run(copilot.run_copilot(None, "How many investigations?",
                                              [{"role": "assistant", "content": "Hi"}]))
    assert out["mode"] == "agentic" and "7 investigations" in out["answer"]
    assert out["tools_used"] == [{"tool": "compliance_overview", "args": {}}]
    assert out["usage"]["input_tokens"] == 400 and out["usage"]["output_tokens"] == 90
    assert out["usage"]["cost_usd"] == round((400 * 2 + 90 * 10) / 1e6, 6)
    first, second = fake.calls
    assert first["messages"][0]["role"] == "user", "history may not start with an assistant turn"
    assert {t["name"] for t in first["tools"]} == set(copilot.TOOLS)
    assert "tool_choice" not in first
    # The assistant turn goes back unchanged, then one user message with the tool result.
    assert second["messages"][-2]["content"] is tool_turn.content
    result = second["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "tu_1" and '"total_investigations": 7' in result["content"]


def test_no_model_uses_intent_router(monkeypatch):
    async def sar_status(db, **_):
        return {"sar_by_status": {"draft": 3}}

    monkeypatch.setitem(copilot.TOOLS, "sar_status", sar_status)
    with use_provider(None):
        out = asyncio.run(copilot.run_copilot(None, "How many SARs are there?"))
    assert out["mode"] == "intent-router" and "draft: 3" in out["answer"]


def test_model_error_degrades_to_intent_router(monkeypatch):
    async def overview(db, **_):
        return {"total_investigations": 1, "high_or_critical": 0, "total_alerts": 1,
                "sar_reports": 0, "average_risk_score": 10}

    monkeypatch.setitem(copilot.TOOLS, "compliance_overview", overview)

    class Boom:
        async def create(self, **kwargs):
            raise RuntimeError("network down")

    p = AnthropicProvider("test-key", "claude-sonnet-5-5")
    p._client = SimpleNamespace(messages=Boom(), beta=SimpleNamespace(messages=Boom()))
    with use_provider(p):
        out = asyncio.run(copilot.run_copilot(None, "give me an overview"))
    assert out["mode"] == "intent-router" and out["degraded"] is True


def test_embeddings_without_gemini_key_fall_back_to_lexical(monkeypatch):
    monkeypatch.setattr(similarity, "get_client", lambda: None)
    assert asyncio.run(similarity._embed(["a", "b"])) is None
