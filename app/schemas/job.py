import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, computed_field


class JobCreated(BaseModel):
    job_id: uuid.UUID
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class JobStatus(BaseModel):
    job_id: uuid.UUID
    status: str
    filename: str
    total_rows: Optional[int]
    processed_rows: int
    failed_rows: int
    error_message: Optional[str]
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def progress_pct(self) -> Optional[float]:
        if self.total_rows:
            return round(self.processed_rows / self.total_rows * 100, 1)
        return None

    class Config:
        from_attributes = True
