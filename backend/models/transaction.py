import uuid
import enum
from datetime import datetime

from sqlalchemy import String, Float, DateTime, JSON, ForeignKey, func, Integer
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


class TransactionType(str, enum.Enum):
    wire_transfer = "wire_transfer"
    cash_deposit = "cash_deposit"
    cash_withdrawal = "cash_withdrawal"
    internal_transfer = "internal_transfer"
    international_wire = "international_wire"
    pos_payment = "pos_payment"
    atm_withdrawal = "atm_withdrawal"
    cheque = "cheque"
    crypto_transfer = "crypto_transfer"


class TransactionStatus(str, enum.Enum):
    completed = "completed"
    pending = "pending"
    failed = "failed"
    reversed = "reversed"
    flagged = "flagged"


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False
    )
    counterparty_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=True
    )
    transaction_type: Mapped[str] = mapped_column(String, nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String, nullable=False, default="NGN")
    direction: Mapped[str] = mapped_column(String, nullable=False)  # inbound/outbound
    counterparty_name: Mapped[str | None] = mapped_column(String, nullable=True)
    counterparty_bank: Mapped[str | None] = mapped_column(String, nullable=True)
    counterparty_country: Mapped[str | None] = mapped_column(String, nullable=True)
    reference: Mapped[str | None] = mapped_column(String, nullable=True)
    channel: Mapped[str | None] = mapped_column(String, nullable=True)  # online/branch/atm/mobile
    status: Mapped[str] = mapped_column(
        String, nullable=False, default=TransactionStatus.completed.value
    )
    risk_flags: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    extra_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    transaction_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
