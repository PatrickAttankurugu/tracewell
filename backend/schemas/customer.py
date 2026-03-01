from uuid import UUID
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from backend.models.customer import CustomerType, RiskRating


class CustomerCreate(BaseModel):
    name: str
    customer_type: CustomerType = CustomerType.individual
    jurisdiction: str | None = None
    risk_rating: RiskRating = RiskRating.unrated
    kyc_data: dict[str, Any] | None = None


class CustomerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    customer_type: str
    jurisdiction: str | None = None
    risk_rating: str
    kyc_data: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
