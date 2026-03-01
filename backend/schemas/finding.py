from uuid import UUID
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class FindingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    investigation_id: UUID
    agent_type: str
    finding_type: str
    evidence: dict[str, Any] | None = None
    confidence_score: float
    created_at: datetime
