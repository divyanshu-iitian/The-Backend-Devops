import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, Any

from pydantic import BaseModel


class TransactionOut(BaseModel):
    id: uuid.UUID
    txn_id: Optional[str]
    date: Optional[date]
    merchant: Optional[str]
    amount: Optional[Decimal]
    currency: Optional[str]
    status: Optional[str]
    category: Optional[str]
    account_id: Optional[str]
    notes: Optional[str]
    is_anomaly: bool
    anomaly_reason: Optional[str]
    llm_category: Optional[str]
    llm_failed: bool

    class Config:
        from_attributes = True


class ResultsOut(BaseModel):
    job_id: uuid.UUID
    transactions: list[TransactionOut]
    anomalies: list[TransactionOut]
    spend_by_category: dict[str, float]
    summary: Optional[Any]
