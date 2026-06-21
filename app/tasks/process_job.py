import time
import uuid
import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import update

from app.celery_app import celery
from app.config import settings
from app.database import SessionLocal
from app.models.job import Job
from app.models.job_summary import JobSummary
from app.models.transaction import Transaction
from app.services.anomaly import detect_anomalies
from app.services.cleaner import clean_rows
from app.services.csv_parser import parse_csv
from app.services.gemini import classify_batch, generate_narrative

logger = logging.getLogger(__name__)


def _chunks(lst: list, n: int):
    for i in range(0, len(lst), n):
        yield lst[i : i + n]


def _build_stats(rows: list[dict]) -> dict:
    """Pre-aggregate stats for the narrative LLM call so we don't dump 90 rows into the prompt."""
    totals: dict[str, float] = {}
    merchant_spend: dict[str, float] = {}
    anomaly_count = 0

    for row in rows:
        amount = row.get("_amount_obj")
        currency = row.get("currency") or "INR"
        merchant = row.get("merchant") or "Unknown"

        if amount is not None:
            totals[currency] = totals.get(currency, 0.0) + float(amount)
            merchant_spend[merchant] = merchant_spend.get(merchant, 0.0) + float(amount)

        if row.get("is_anomaly"):
            anomaly_count += 1

    top_merchants = dict(
        sorted(merchant_spend.items(), key=lambda x: x[1], reverse=True)[:3]
    )

    category_spend: dict[str, float] = {}
    for row in rows:
        cat = row.get("llm_category") or row.get("category") or "Uncategorised"
        amount = row.get("_amount_obj")
        if amount is not None:
            category_spend[cat] = category_spend.get(cat, 0.0) + float(amount)

    return {
        "totals": totals,
        "top_merchants": top_merchants,
        "anomaly_count": anomaly_count,
        "categories": category_spend,
        "total_transactions": len(rows),
    }


@celery.task(bind=True, max_retries=3, default_retry_delay=10)
def process_job(self, job_id: str, csv_content: str):
    job_uuid = uuid.UUID(job_id)
    db = SessionLocal()
    start = time.time()

    try:
        # Mark as processing
        db.execute(update(Job).where(Job.id == job_uuid).values(status="processing"))
        db.commit()
        logger.info("job.started", extra={"job_id": job_id})

        # ── Step 1: Parse + Clean ──────────────────────────────────────────────
        content_bytes = csv_content.encode("latin-1")
        raw_rows = parse_csv(content_bytes)
        row_count_raw = len(raw_rows)

        rows = clean_rows(raw_rows)
        row_count_clean = len(rows)

        db.execute(
            update(Job)
            .where(Job.id == job_uuid)
            .values(row_count_raw=row_count_raw, row_count_clean=row_count_clean)
        )
        db.commit()

        # ── Step 2: Anomaly Detection ──────────────────────────────────────────
        rows = detect_anomalies(rows)

        # ── Step 3: LLM Classification (batched) ──────────────────────────────
        uncategorised_indices = [
            i for i, r in enumerate(rows) if r.get("category") == "Uncategorised"
        ]

        if uncategorised_indices:
            batch_size = settings.LLM_BATCH_SIZE
            for batch_num, chunk_indices in enumerate(
                _chunks(uncategorised_indices, batch_size)
            ):
                batch = [rows[i] for i in chunk_indices]
                logger.info(
                    "llm.batch_start",
                    extra={"job_id": job_id, "batch_index": batch_num, "size": len(batch)},
                )
                result_batch = classify_batch(batch, job_id, batch_num)
                for i, updated_row in zip(chunk_indices, result_batch):
                    rows[i] = updated_row

        # ── Step 4: Persist Transactions ───────────────────────────────────────
        db_rows = []
        for row in rows:
            effective_category = (
                row.get("llm_category")
                or row.get("category")
                or "Uncategorised"
            )
            raw_payload = {
                k: str(v) if isinstance(v, Decimal) else v
                for k, v in row.items()
                if not k.startswith("_")
            }
            txn = Transaction(
                job_id=job_uuid,
                txn_id=row.get("txn_id"),
                date=row.get("_date_obj"),
                merchant=row.get("merchant"),
                amount=row.get("_amount_obj"),
                currency=row.get("currency"),
                status=row.get("status"),
                category=effective_category,
                account_id=row.get("account_id"),
                notes=row.get("notes"),
                is_anomaly=row.get("is_anomaly", False),
                anomaly_reason=row.get("anomaly_reason"),
                llm_category=row.get("llm_category"),
                llm_failed=row.get("llm_failed", False),
                raw_payload=raw_payload,
            )
            db_rows.append(txn)

        db.add_all(db_rows)
        db.commit()

        # ── Step 5: LLM Narrative Summary ─────────────────────────────────────
        stats = _build_stats(rows)
        narrative_data = generate_narrative(stats, job_id)

        if narrative_data:
            summary = JobSummary(
                job_id=job_uuid,
                total_spend_by_currency=narrative_data.get("total_spend_by_currency", {}),
                top_3_merchants=narrative_data.get("top_3_merchants", []),
                anomaly_count=narrative_data.get("anomaly_count", stats["anomaly_count"]),
                narrative=narrative_data.get("narrative"),
                risk_level=narrative_data.get("risk_level"),
            )
            db.add(summary)
            db.commit()

        # ── Finalize ───────────────────────────────────────────────────────────
        db.execute(
            update(Job)
            .where(Job.id == job_uuid)
            .values(status="completed", completed_at=datetime.now(timezone.utc))
        )
        db.commit()

        duration = round(time.time() - start, 2)
        logger.info(
            "job.completed",
            extra={"job_id": job_id, "row_count_clean": row_count_clean, "duration_s": duration},
        )

    except Exception as exc:
        logger.error("job.failed", extra={"job_id": job_id, "error": str(exc)})
        try:
            db.execute(
                update(Job)
                .where(Job.id == job_uuid)
                .values(status="failed", error_message=str(exc))
            )
            db.commit()
        except Exception:
            pass
        raise self.retry(exc=exc)
    finally:
        db.close()
