import uuid
import enum
from datetime import datetime

from sqlalchemy import String, DateTime, JSON, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class CustomerType(str, enum.Enum):
    individual = "individual"
    corporate = "corporate"


class RiskRating(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    unrated = "unrated"


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    customer_type: Mapped[str] = mapped_column(
        String, nullable=False, default=CustomerType.individual.value
    )
    jurisdiction: Mapped[str | None] = mapped_column(String, nullable=True)
    risk_rating: Mapped[str] = mapped_column(
        String, nullable=False, default=RiskRating.unrated.value
    )
    kyc_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
