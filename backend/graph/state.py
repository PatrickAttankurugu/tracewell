from typing import TypedDict, Annotated
from enum import Enum


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class InvestigationState(TypedDict):
    investigation_id: str
    alert_data: dict
    customer_data: dict
    # Agent findings
    triage_result: dict | None
    research_findings: dict | None
    document_findings: dict | None
    regulatory_findings: dict | None
    risk_assessment: dict | None
    # Final outputs
    risk_level: str | None
    risk_score: float | None
    sar_draft: dict | None
    decision: str | None
    errors: list[str]
    # Progress tracking
    current_agent: str | None
    status_updates: list[dict]
