import uuid
from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel


class TransactionResultOut(BaseModel):
    id: uuid.UUID
    row_number: int
    raw_data: dict[str, Any]
    category: Optional[str]
    risk_level: Optional[str]
    is_anomaly: Optional[bool]
    confidence_score: Optional[float]
    summary: Optional[str]
    processing_error: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ResultsPage(BaseModel):
    job_id: uuid.UUID
    total: int
    page: int
    page_size: int
    results: list[TransactionResultOut]
