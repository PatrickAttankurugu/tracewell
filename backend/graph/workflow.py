import logging

from langgraph.graph import StateGraph, END

from backend.graph.state import InvestigationState
from backend.services.tracing import traced_node
from backend.graph.nodes import (
    triage_node,
    research_node,
    document_node,
    regulatory_node,
    network_analysis_node,
    risk_assessment_node,
    decision_node,
    sar_node,
    auto_close_node,
    escalation_node,
    route_decision,
)

logger = logging.getLogger(__name__)


def build_investigation_graph():
    """Build the LangGraph investigation workflow with network analysis."""
    graph = StateGraph(InvestigationState)

    # Ten nodes. Each is wrapped so an active trace records its latency, LLM calls,
    # tool calls and fallbacks (no-op when no trace is active).
    graph.add_node("triage", traced_node("triage", triage_node))
    graph.add_node("research", traced_node("research", research_node))
    graph.add_node("document_analysis", traced_node("document_analysis", document_node))
    graph.add_node("regulatory", traced_node("regulatory", regulatory_node))
    graph.add_node("network_analysis", traced_node("network_analysis", network_analysis_node))
    graph.add_node("risk_assessment", traced_node("risk_assessment", risk_assessment_node))
    graph.add_node("decision", traced_node("decision", decision_node))
    graph.add_node("sar_generation", traced_node("sar_generation", sar_node))
    graph.add_node("auto_close", traced_node("auto_close", auto_close_node))
    graph.add_node("escalation", traced_node("escalation", escalation_node))

    # Entry point
    graph.set_entry_point("triage")

    # After triage, fan out to 4 parallel agents
    graph.add_edge("triage", "research")
    graph.add_edge("triage", "document_analysis")
    graph.add_edge("triage", "regulatory")
    graph.add_edge("triage", "network_analysis")

    # All 4 agents converge to risk assessment
    graph.add_edge("research", "risk_assessment")
    graph.add_edge("document_analysis", "risk_assessment")
    graph.add_edge("regulatory", "risk_assessment")
    graph.add_edge("network_analysis", "risk_assessment")

    # Risk assessment leads to decision
    graph.add_edge("risk_assessment", "decision")

    # Decision routes conditionally
    graph.add_conditional_edges(
        "decision",
        route_decision,
        {
            "sar_generation": "sar_generation",
            "escalation": "escalation",
            "auto_close": "auto_close",
        },
    )

    # Terminal nodes
    graph.add_edge("sar_generation", END)
    graph.add_edge("auto_close", END)
    graph.add_edge("escalation", END)

    return graph.compile()


# Singleton compiled graph
investigation_graph = build_investigation_graph()
