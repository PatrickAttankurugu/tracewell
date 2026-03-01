from uuid import UUID
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.models.sar_report import SARStatus


class SARResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    investigation_id: UUID
    narrative: str
    risk_indicators: list[Any] | None = None
    status: str
    reviewed_by: str | None = None
    submitted_at: datetime | None = None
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
