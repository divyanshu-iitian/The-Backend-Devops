import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import settings
from app.database import get_db
from app.models.job import Job
from app.models.transaction import TransactionResult
from app.schemas.job import JobCreated, JobStatus
from app.schemas.transaction import ResultsPage, TransactionResultOut
from app.tasks.process_job import process_job

router = APIRouter()

MAX_BYTES = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@router.post("/jobs", response_model=JobCreated, status_code=202)
async def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted.")

    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max size is {settings.MAX_UPLOAD_SIZE_MB}MB.",
        )
    if not content.strip():
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    job = Job(filename=file.filename)
    db.add(job)
    db.commit()
    db.refresh(job)

    # Encode bytes to string for Celery JSON serialization
    process_job.delay(str(job.id), content.decode("latin-1"))

    return JobCreated(job_id=job.id, status=job.status, created_at=job.created_at)


@router.get("/jobs/{job_id}", response_model=JobStatus)
def get_job(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get("/jobs/{job_id}/results", response_model=ResultsPage)
def get_results(
    job_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    risk_level: Optional[str] = Query(None),
    is_anomaly: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    query = db.query(TransactionResult).filter(TransactionResult.job_id == job_id)

    if risk_level:
        query = query.filter(TransactionResult.risk_level == risk_level)
    if is_anomaly is not None:
        query = query.filter(TransactionResult.is_anomaly == is_anomaly)

    total = query.count()
    rows = (
        query.order_by(TransactionResult.row_number)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return ResultsPage(
        job_id=job_id,
        total=total,
        page=page,
        page_size=page_size,
        results=[TransactionResultOut.model_validate(r) for r in rows],
    )
