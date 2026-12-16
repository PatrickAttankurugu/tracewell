"""Tracing hooks: no-op without a trace, attributed records with one."""
import asyncio

from backend.agents.document import DocumentAgent
from backend.services.tracing import start_trace, tool, traced_node


@tool("demo.add", args=lambda a, b: {"a": a, "b": b}, result=lambda r: {"sum": r})
def add(a, b):
    return a + b


def test_tool_is_noop_without_trace():
    assert add(1, 2) == 3


def test_tool_and_node_are_recorded():
    async def node(state):
        add(2, 3)
        return {}

    async def go():
        with start_trace() as trace:
            await traced_node("n1", node)({})
        return trace.to_dict()

    t = asyncio.run(go())
    step = t["steps"][0]
    assert step["name"] == "n1" and step["latency_ms"] >= 0
    assert step["tool_calls"][0]["tool"] == "demo.add"
    assert step["tool_calls"][0]["args"] == {"a": 2, "b": 3}
    assert step["tool_calls"][0]["result"] == {"sum": 5}


def test_node_error_is_recorded_and_reraised():
    async def boom(state):
        raise ValueError("bad")

    async def go():
        with start_trace() as trace:
            try:
                await traced_node("b", boom)({})
            except ValueError:
                pass
        return trace.to_dict()

    assert "ValueError" in asyncio.run(go())["steps"][0]["error"]


def test_plain_date_expiry_is_flagged():
    # Regression: a naive ISO date used to raise TypeError inside the check and be ignored.
    checks = DocumentAgent()._run_consistency_checks(
        {"name": "a"}, {"document_name": "a", "id_expiry": "2020-01-01",
                        "id_document": "x", "proof_of_address": "y"})
    assert any(c["check"] == "id_expiry" and c["status"] == "expired" for c in checks)
