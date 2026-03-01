from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class DashboardStats(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_alerts: int = 0
    pending_investigations: int = 0
    completed_investigations: int = 0
    escalated_cases: int = 0
    sar_reports_filed: int = 0
    average_risk_score: float | None = None


class RecentActivity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    action: str
    agent: str
    details: dict[str, Any] | None = None
    timestamp: datetime
