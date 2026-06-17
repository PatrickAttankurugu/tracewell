from uuid import UUID
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.models.sar_report import SARStatus


class SARResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    investigation_id: UUID
    reference_number: str | None = None
    narrative: str
    risk_indicators: list[Any] | None = None
    sar_payload: dict[str, Any] | None = None
    status: str
    filing_priority: str | None = None
    reviewed_by: str | None = None
    rejection_reason: str | None = None
    regulatory_deadline: datetime | None = None
    submitted_at: datetime | None = None
    filed_at: datetime | None = None
    created_at: datetime


class SARSubmit(BaseModel):
    investigation_id: UUID
    narrative: str
    risk_indicators: list[Any] | None = None


class SARUpdate(BaseModel):
    narrative: str | None = None
    risk_indicators: list[Any] | None = None
    status: SARStatus | None = None
    reviewed_by: str | None = None
