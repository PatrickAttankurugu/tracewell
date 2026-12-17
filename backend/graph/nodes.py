import logging
from datetime import datetime, timezone

from backend.graph.state import InvestigationState

logger = logging.getLogger(__name__)


async def triage_node(state: InvestigationState) -> dict:
    """Quick pre-screen to determine investigation priority."""
    logger.info(f"Triage: Investigation {state['investigation_id']}")

    alert_data = state["alert_data"]
    customer_data = state["customer_data"]

    priority = alert_data.get("priority", "medium")
    existing_risk = customer_data.get("risk_rating", "unrated")

    priority_scores = {"low": 1, "medium": 2, "high": 3, "critical": 4}
    risk_scores = {"unrated": 1, "low": 1, "medium": 2, "high": 3}

    triage_score = priority_scores.get(priority, 2) + risk_scores.get(existing_risk, 1)

    triage_result = {
        "triage_score": triage_score,
        "priority": priority,
        "existing_risk": existing_risk,
        "recommended_depth": "full" if triage_score >= 4 else "standard",
        "has_transactions": len(state.get("transactions", [])) > 0,
        "transaction_count": len(state.get("transactions", [])),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    return {
        "triage_result": triage_result,
        "current_agent": "triage",
        "status_updates": [
            {"agent": "triage", "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def research_node(state: InvestigationState) -> dict:
    """Research agent: searches watchlists, PEP databases, adverse media."""
    from backend.agents.research import ResearchAgent

    logger.info(f"Research: Investigation {state['investigation_id']}")

    agent = ResearchAgent()
    findings = await agent.investigate(
        customer_data=state["customer_data"],
        alert_data=state["alert_data"],
    )

    return {
        "research_findings": findings,
        "current_agent": "research",
        "status_updates": [
            {"agent": "research", "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def document_node(state: InvestigationState) -> dict:
    """Document analysis agent: analyzes KYC documents."""
    from backend.agents.document import DocumentAgent

    logger.info(f"Document Analysis: Investigation {state['investigation_id']}")

    agent = DocumentAgent()
    findings = await agent.analyze(
        customer_data=state["customer_data"],
        alert_data=state["alert_data"],
    )

    return {
        "document_findings": findings,
        "current_agent": "document_analysis",
        "status_updates": [
            {"agent": "document_analysis", "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def regulatory_node(state: InvestigationState) -> dict:
    """Regulatory agent: checks compliance requirements."""
    from backend.agents.regulatory import RegulatoryAgent

    logger.info(f"Regulatory Check: Investigation {state['investigation_id']}")

    agent = RegulatoryAgent()
    findings = await agent.check_compliance(
        customer_data=state["customer_data"],
        alert_data=state["alert_data"],
    )

    return {
        "regulatory_findings": findings,
        "current_agent": "regulatory",
        "status_updates": [
            {"agent": "regulatory", "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def network_analysis_node(state: InvestigationState) -> dict:
    """Network analysis agent: graph-based transaction pattern detection."""
    from backend.agents.network import NetworkAnalysisAgent

    logger.info(f"Network Analysis: Investigation {state['investigation_id']}")

    agent = NetworkAnalysisAgent()
    findings = await agent.analyze(
        customer_data=state["customer_data"],
        alert_data=state["alert_data"],
        transactions=state.get("transactions", []),
    )

    return {
        "network_findings": findings,
        "current_agent": "network_analysis",
        "status_updates": [
            {"agent": "network_analysis", "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def risk_assessment_node(state: InvestigationState) -> dict:
    """Risk assessment agent: synthesizes all findings including network analysis."""
    from backend.agents.risk_assessment import RiskAssessmentAgent

    logger.info(f"Risk Assessment: Investigation {state['investigation_id']}")

    agent = RiskAssessmentAgent()
    assessment = await agent.assess(
        research_findings=state.get("research_findings", {}),
        document_findings=state.get("document_findings", {}),
        regulatory_findings=state.get("regulatory_findings", {}),
        customer_data=state["customer_data"],
        alert_data=state["alert_data"],
        network_findings=state.get("network_findings", {}),
        transactions=state.get("transactions", []),
    )

    return {
        "risk_assessment": assessment,
        "risk_score": assessment.get("risk_score", 0),
        "risk_level": assessment.get("risk_level", "low"),
        "current_agent": "risk_assessment",
        "status_updates": [
            {"agent": "risk_assessment", "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def decision_node(state: InvestigationState) -> dict:
    """Route on the shared score bands plus policy floors (see backend/graph/policy.py)."""
    from backend.graph.policy import decide

    decision, explanation = decide(state)

    return {
        "decision": decision,
        "status_updates": [
            {"agent": "decision", "status": "completed", "decision": decision,
             "explanation": explanation,
             "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def sar_node(state: InvestigationState) -> dict:
    """SAR generation agent: drafts suspicious activity report."""
    from backend.agents.sar import SARAgent

    logger.info(f"SAR Generation: Investigation {state['investigation_id']}")

    agent = SARAgent()
    sar_draft = await agent.generate(
        investigation_id=state["investigation_id"],
        customer_data=state["customer_data"],
        alert_data=state["alert_data"],
        research_findings=state.get("research_findings", {}),
        document_findings=state.get("document_findings", {}),
        regulatory_findings=state.get("regulatory_findings", {}),
        risk_assessment=state.get("risk_assessment", {}),
        network_findings=state.get("network_findings", {}),
        transactions=state.get("transactions", []),
    )

    return {
        "sar_draft": sar_draft,
        "current_agent": "sar_generation",
        "status_updates": [
            {"agent": "sar_generation", "status": "completed", "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def auto_close_node(state: InvestigationState) -> dict:
    """Auto-close low risk investigations."""
    logger.info(f"Auto-closing: Investigation {state['investigation_id']}")
    return {
        "status_updates": [
            {"agent": "auto_close", "status": "completed",
             "detail": "Investigation auto-closed due to low risk",
             "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


async def escalation_node(state: InvestigationState) -> dict:
    """Escalate medium risk cases for human review."""
    logger.info(f"Escalating: Investigation {state['investigation_id']}")
    return {
        "status_updates": [
            {"agent": "escalation", "status": "completed",
             "detail": "Investigation escalated for human review",
             "timestamp": datetime.now(timezone.utc).isoformat()}
        ],
    }


def route_decision(state: InvestigationState) -> str:
    """Route based on decision node output."""
    decision = state.get("decision", "low")
    if decision in ("high", "critical"):
        return "sar_generation"
    elif decision == "medium":
        return "escalation"
    return "auto_close"
