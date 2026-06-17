from uuid import UUID
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.schemas.finding import FindingResponse


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    alert_id: UUID
    customer_id: UUID
    status: str
    risk_score: float | None = None
    risk_level: str | None = None
    findings_summary: dict[str, Any] | None = None
    assigned_analyst_id: UUID | None = None
    assigned_analyst_name: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class InvestigationDetail(InvestigationResponse):
    findings: list[FindingResponse] = []


class InvestigationList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    investigations: list[InvestigationResponse]
    total: int
