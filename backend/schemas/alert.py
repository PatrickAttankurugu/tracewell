from uuid import UUID
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.models.alert import AlertType, AlertPriority


class AlertCreate(BaseModel):
    type: AlertType
    source: str
    customer_id: UUID
    raw_data: dict[str, Any] | None = None
    priority: AlertPriority = AlertPriority.medium


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: str
    source: str
    customer_id: UUID
    raw_data: dict[str, Any] | None = None
    priority: str
    processed: bool
    created_at: datetime


class AlertList(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alerts: list[AlertResponse]
    total: int
