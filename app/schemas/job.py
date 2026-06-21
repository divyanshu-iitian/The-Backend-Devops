import uuid
from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel
from app.schemas.summary import SummaryOut


class JobCreated(BaseModel):
    job_id: uuid.UUID
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class JobStatusOut(BaseModel):
    job_id: uuid.UUID
    status: str
    filename: str
    row_count_raw: Optional[int] = None
    row_count_clean: Optional[int] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    summary: Optional[SummaryOut] = None

    class Config:
        from_attributes = True


class JobListItem(BaseModel):
    job_id: uuid.UUID
    status: str
    filename: str
    row_count_raw: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class JobListOut(BaseModel):
    total: int
    page: int
    page_size: int
    jobs: list[JobListItem]
