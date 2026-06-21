from typing import Optional
from pydantic import BaseModel


class SummaryOut(BaseModel):
    total_spend_by_currency: dict
    top_3_merchants: list[str]
    anomaly_count: int
    narrative: Optional[str]
    risk_level: Optional[str]

    class Config:
        from_attributes = True
