import uuid
import enum
from datetime import datetime

from sqlalchemy import String, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class AnalystRole(str, enum.Enum):
    analyst = "analyst"
    senior_analyst = "senior_analyst"
    compliance_officer = "compliance_officer"
    admin = "admin"


class Analyst(Base):
    """A compliance analyst / officer. Tracewell is SSO-ready: this entity models
    case ownership and the maker/checker split (analyst drafts, officer approves a SAR)
    without gating the public demo behind a login wall."""

    __tablename__ = "analysts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    role: Mapped[str] = mapped_column(
        String, nullable=False, default=AnalystRole.analyst.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
