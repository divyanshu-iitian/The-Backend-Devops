from fastapi import FastAPI
from app.api.v1 import jobs, health
from app.middleware import RequestIDMiddleware

app = FastAPI(
    title="AI Transaction Processing Pipeline",
    description="Upload a CSV of transactions; pipeline cleans, detects anomalies, and classifies via Gemini Flash.",
    version="1.0.0",
)

app.add_middleware(RequestIDMiddleware)

app.include_router(health.router, tags=["Health"])
app.include_router(jobs.router, prefix="/jobs", tags=["Jobs"])
