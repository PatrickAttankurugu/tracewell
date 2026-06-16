import operator
from typing import Annotated, TypedDict
from enum import Enum


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


def _take_latest(_current: str | None, new: str | None) -> str | None:
    """Reducer for a field written by parallel branches; any single value is fine."""
    return new


class InvestigationState(TypedDict):
    investigation_id: str
    alert_data: dict
    customer_data: dict
    transactions: list[dict]
    # Agent findings
    triage_result: dict | None
    research_findings: dict | None
    document_findings: dict | None
    regulatory_findings: dict | None
    network_findings: dict | None
    risk_assessment: dict | None
    # Final outputs
    risk_level: str | None
    risk_score: float | None
    sar_draft: dict | None
    decision: str | None
    errors: Annotated[list[str], operator.add]
    # Progress tracking (written concurrently by parallel agents -> reducers required)
    current_agent: Annotated[str | None, _take_latest]
    status_updates: Annotated[list[dict], operator.add]
