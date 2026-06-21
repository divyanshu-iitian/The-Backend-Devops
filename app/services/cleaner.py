import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional


_DATE_FORMATS = ["%d-%m-%Y", "%Y/%m/%d", "%Y-%m-%d"]


def _parse_date(raw: str) -> Optional[date]:
    raw = raw.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(raw: str) -> Optional[Decimal]:
    # Strip anything that's not a digit or decimal point
    cleaned = re.sub(r"[^\d.]", "", raw.strip())
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _row_key(row: dict) -> tuple:
    """Dedup key across all meaningful fields."""
    return tuple(
        row.get(f, "").strip()
        for f in ["txn_id", "date", "merchant", "amount", "currency", "status", "category", "account_id", "notes"]
    )


def clean_rows(raw_rows: list[dict]) -> list[dict]:
    seen = set()
    cleaned = []

    for row in raw_rows:
        key = _row_key(row)
        if key in seen:
            continue
        seen.add(key)

        txn_id = row.get("txn_id", "").strip() or None
        merchant = row.get("merchant", "").strip()
        currency = row.get("currency", "").strip().upper() or None
        status = row.get("status", "").strip().upper() or None
        account_id = row.get("account_id", "").strip() or None
        notes = row.get("notes", "").strip() or None

        raw_date = row.get("date", "").strip()
        parsed_date = _parse_date(raw_date)

        raw_amount = row.get("amount", "").strip()
        parsed_amount = _parse_amount(raw_amount)

        raw_category = row.get("category", "").strip()
        category = raw_category if raw_category else "Uncategorised"

        cleaned.append({
            "txn_id": txn_id,
            "merchant": merchant,
            "currency": currency,
            "status": status,
            "account_id": account_id,
            "notes": notes,
            "category": category,
            # parsed typed values — prefixed _ so they're excluded from raw_payload
            "_date_obj": parsed_date,
            "_amount_obj": parsed_amount,
            # keep originals for raw_payload
            "_raw_date": raw_date,
            "_raw_amount": raw_amount,
        })

    return cleaned
