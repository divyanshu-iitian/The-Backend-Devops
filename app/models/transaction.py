import uuid
from datetime import datetime, date, timezone

from sqlalchemy import String, Boolean, Text, Date, Numeric, DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.db_types import guid, json_type


def utcnow():
    return datetime.now(timezone.utc)


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(guid(), primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(
        guid(), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    txn_id: Mapped[str] = mapped_column(String(50), nullable=True)
    date: Mapped[date] = mapped_column(Date, nullable=True)
    merchant: Mapped[str] = mapped_column(String(255), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=True)
    account_id: Mapped[str] = mapped_column(String(50), nullable=True)
    notes: Mapped[str] = mapped_column(Text, nullable=True)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    anomaly_reason: Mapped[str] = mapped_column(Text, nullable=True)
    llm_category: Mapped[str] = mapped_column(String(100), nullable=True)
    llm_failed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_payload: Mapped[dict] = mapped_column(json_type(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_transactions_job_anomaly", "job_id", "is_anomaly"),
    )
