import uuid
import logging
from decimal import Decimal

from sqlalchemy import update

from app.celery_app import celery
from app.database import SessionLocal
from app.models.job import Job
from app.models.transaction import TransactionResult
from app.services.csv_parser import iter_csv
from app.services.gemini import analyze_transaction

logger = logging.getLogger(__name__)

BATCH_SIZE = 10


def _set_job_status(db, job_id: uuid.UUID, status: str, **kwargs):
    db.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(status=status, **kwargs)
    )
    db.commit()


@celery.task(bind=True, max_retries=3, default_retry_delay=10)
def process_job(self, job_id: str, csv_content: str):
    job_uuid = uuid.UUID(job_id)
    db = SessionLocal()

    try:
        _set_job_status(db, job_uuid, "processing")

        # Count rows first so we can report total_rows
        content_bytes = csv_content.encode("latin-1")
        rows = list(iter_csv(content_bytes))
        total = len(rows)

        _set_job_status(db, job_uuid, "processing", total_rows=total)

        batch = []
        processed = 0
        failed = 0

        for row_number, row_data in rows:
            result = TransactionResult(
                job_id=job_uuid,
                row_number=row_number,
                raw_data=row_data,
            )

            try:
                analysis = analyze_transaction(row_data)
                result.category = analysis.get("category")
                result.risk_level = analysis.get("risk_level")
                result.is_anomaly = analysis.get("is_anomaly")
                score = analysis.get("confidence_score")
                result.confidence_score = Decimal(str(score)) if score is not None else None
                result.summary = analysis.get("summary")
                processed += 1
            except Exception as e:
                logger.warning("Row %d failed: %s", row_number, e)
                result.processing_error = str(e)
                failed += 1

            batch.append(result)

            if len(batch) >= BATCH_SIZE:
                db.add_all(batch)
                db.execute(
                    update(Job)
                    .where(Job.id == job_uuid)
                    .values(processed_rows=processed, failed_rows=failed)
                )
                db.commit()
                batch = []

        # Flush remaining
        if batch:
            db.add_all(batch)
            db.commit()

        _set_job_status(
            db, job_uuid, "completed",
            processed_rows=processed,
            failed_rows=failed,
        )

    except Exception as exc:
        logger.exception("Job %s failed at task level", job_id)
        try:
            _set_job_status(db, job_uuid, "failed", error_message=str(exc))
        except Exception:
            pass
        raise self.retry(exc=exc)
    finally:
        db.close()
