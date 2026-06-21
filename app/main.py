from fastapi import FastAPI
from app.api.v1 import jobs, health

app = FastAPI(
    title="AI Transaction Processing Pipeline",
    description="Upload a CSV of transactions; Gemini Flash classifies each one asynchronously.",
    version="1.0.0",
)

app.include_router(health.router, tags=["Health"])
app.include_router(jobs.router, prefix="/api/v1", tags=["Jobs"])
