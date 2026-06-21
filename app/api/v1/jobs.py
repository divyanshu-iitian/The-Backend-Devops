import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.job import Job
from app.models.job_summary import JobSummary
from app.models.transaction import Transaction
from app.schemas.job import JobCreated, JobListItem, JobListOut, JobStatusOut
from app.schemas.summary import SummaryOut
from app.schemas.transaction import ResultsOut, TransactionOut
from app.tasks.process_job import process_job

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_BYTES = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


@router.post("/upload", response_model=JobCreated, status_code=202)
async def upload_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")

    content = await file.read()
    if not content.strip():
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max allowed: {settings.MAX_UPLOAD_SIZE_MB}MB.",
        )

    job = Job(filename=file.filename)
    db.add(job)
    db.commit()
    db.refresh(job)

    logger.info("job.created", extra={"job_id": str(job.id), "filename": file.filename})

    # Encode bytes as latin-1 string for JSON-safe Celery transport
    process_job.delay(str(job.id), content.decode("latin-1"))

    return JobCreated(job_id=job.id, status=job.status, created_at=job.created_at)


@router.get("/{job_id}/status", response_model=JobStatusOut)
def get_job_status(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    summary_out = None
    if job.status == "completed":
        summary_row = db.query(JobSummary).filter(JobSummary.job_id == job_id).first()
        if summary_row:
            summary_out = SummaryOut(
                total_spend_by_currency=summary_row.total_spend_by_currency,
                top_3_merchants=summary_row.top_3_merchants,
                anomaly_count=summary_row.anomaly_count,
                narrative=summary_row.narrative,
                risk_level=summary_row.risk_level,
            )

    return JobStatusOut(
        job_id=job.id,
        status=job.status,
        filename=job.filename,
        row_count_raw=job.row_count_raw,
        row_count_clean=job.row_count_clean,
        error_message=job.error_message,
        created_at=job.created_at,
        completed_at=job.completed_at,
        summary=summary_out,
    )


@router.get("/{job_id}/results", response_model=ResultsOut)
def get_job_results(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status not in ("completed", "failed"):
        raise HTTPException(status_code=409, detail=f"Job is not complete yet (status: {job.status}).")

    transactions = (
        db.query(Transaction)
        .filter(Transaction.job_id == job_id)
        .order_by(Transaction.date)
        .all()
    )

    anomalies = [t for t in transactions if t.is_anomaly]

    # Compute spend by category from typed columns
    spend_rows = (
        db.query(Transaction.category, func.sum(Transaction.amount))
        .filter(Transaction.job_id == job_id)
        .group_by(Transaction.category)
        .all()
    )
    spend_by_category = {cat: float(total or 0) for cat, total in spend_rows}

    summary_row = db.query(JobSummary).filter(JobSummary.job_id == job_id).first()
    summary_out = None
    if summary_row:
        summary_out = SummaryOut(
            total_spend_by_currency=summary_row.total_spend_by_currency,
            top_3_merchants=summary_row.top_3_merchants,
            anomaly_count=summary_row.anomaly_count,
            narrative=summary_row.narrative,
            risk_level=summary_row.risk_level,
        )

    return ResultsOut(
        job_id=job_id,
        transactions=[TransactionOut.model_validate(t) for t in transactions],
        anomalies=[TransactionOut.model_validate(t) for t in anomalies],
        spend_by_category=spend_by_category,
        summary=summary_out,
    )


@router.get("", response_model=JobListOut)
def list_jobs(
    status: Optional[str] = Query(None, description="Filter by status: pending, processing, completed, failed"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Job)
    if status:
        query = query.filter(Job.status == status)

    total = query.count()
    jobs = (
        query.order_by(Job.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return JobListOut(
        total=total,
        page=page,
        page_size=page_size,
        jobs=[
            JobListItem(
                job_id=j.id,
                status=j.status,
                filename=j.filename,
                row_count_raw=j.row_count_raw,
                created_at=j.created_at,
            )
            for j in jobs
        ],
    )
