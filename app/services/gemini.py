import json
import re
import logging
from typing import Optional

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.config import settings

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {
    "Food", "Shopping", "Travel", "Transport",
    "Utilities", "Cash Withdrawal", "Entertainment", "Other",
}

_CLASSIFY_PROMPT = """\
You are a financial transaction classifier.

Classify each transaction into exactly one category:
Food | Shopping | Travel | Transport | Utilities | Cash Withdrawal | Entertainment | Other

Input JSON array:
{transactions_json}

Respond with ONLY a JSON array. Each element must have "row_index" (integer) and "category" (string):
[{{"row_index": 0, "category": "Food"}}, ...]

No markdown, no explanation, just the JSON array."""

_NARRATIVE_PROMPT = """\
Analyze these financial transaction statistics and return ONLY valid JSON matching this exact schema:
{{
  "total_spend_by_currency": {{"INR": 0.0, "USD": 0.0}},
  "top_3_merchants": ["merchant1", "merchant2", "merchant3"],
  "anomaly_count": 0,
  "narrative": "2-3 sentence plain English summary of spending patterns and risk",
  "risk_level": "low"
}}

risk_level must be one of: low | medium | high

Transaction statistics:
{stats_json}

Return ONLY the JSON object, no markdown."""


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _get_model():
    genai.configure(api_key=settings.GEMINI_API_KEY)
    return genai.GenerativeModel("gemini-1.5-flash")


@retry(
    retry=retry_if_exception_type(Exception),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    reraise=True,
)
def _call_gemini(model, prompt: str) -> str:
    response = model.generate_content(prompt)
    return response.text


def classify_batch(rows: list[dict], job_id: str, batch_index: int) -> list[dict]:
    """
    Single LLM call for a batch of uncategorised rows.
    Returns rows with llm_category set (or llm_failed=True if all retries exhausted).
    """
    if settings.MOCK_GEMINI:
        merchant_map = {
            "Swiggy": "Food", "Zomato": "Food", "Amazon": "Shopping",
            "Flipkart": "Shopping", "IRCTC": "Travel", "MakeMyTrip": "Travel",
            "Ola": "Transport", "Jio Recharge": "Utilities",
            "BookMyShow": "Entertainment", "HDFC ATM": "Cash Withdrawal",
        }
        for row in rows:
            row["llm_category"] = merchant_map.get(row.get("merchant", ""), "Other")
            row["llm_failed"] = False
        return rows

    transactions_input = [
        {
            "row_index": i,
            "merchant": row.get("merchant", ""),
            "amount": str(row.get("_amount_obj") or ""),
            "currency": row.get("currency", ""),
            "notes": row.get("notes", ""),
        }
        for i, row in enumerate(rows)
    ]

    model = _get_model()
    prompt = _CLASSIFY_PROMPT.format(transactions_json=json.dumps(transactions_input))

    try:
        raw = _call_gemini(model, prompt)
        results = json.loads(_strip_fences(raw))
        index_map = {item["row_index"]: item["category"] for item in results}

        for i, row in enumerate(rows):
            cat = index_map.get(i, "").strip()
            row["llm_category"] = cat if cat in VALID_CATEGORIES else "Other"
            row["llm_failed"] = False

    except Exception as exc:
        logger.error(
            "llm.failed",
            extra={"job_id": job_id, "batch_index": batch_index, "error": str(exc)},
        )
        for row in rows:
            row["llm_category"] = None
            row["llm_failed"] = True

    return rows


def generate_narrative(stats: dict, job_id: str) -> Optional[dict]:
    """Single final LLM call for the job-level narrative summary."""
    if settings.MOCK_GEMINI:
        totals = stats.get("totals", {})
        merchants = list(stats.get("top_merchants", {}).keys())[:3]
        return {
            "total_spend_by_currency": {k: round(v, 2) for k, v in totals.items()},
            "top_3_merchants": merchants,
            "anomaly_count": stats.get("anomaly_count", 0),
            "narrative": (
                "Mock narrative — set MOCK_GEMINI=false for real Gemini analysis. "
                "The account shows a mix of domestic and international transactions."
            ),
            "risk_level": "low",
        }

    model = _get_model()
    prompt = _NARRATIVE_PROMPT.format(stats_json=json.dumps(stats, default=str))

    try:
        raw = _call_gemini(model, prompt)
        result = json.loads(_strip_fences(raw))
        _validate_narrative(result)
        return result
    except Exception as exc:
        logger.error("llm.narrative_failed", extra={"job_id": job_id, "error": str(exc)})
        return None


def _validate_narrative(data: dict):
    required = {"total_spend_by_currency", "top_3_merchants", "anomaly_count", "narrative", "risk_level"}
    missing = required - data.keys()
    if missing:
        raise ValueError(f"Narrative missing keys: {missing}")
    if data["risk_level"] not in {"low", "medium", "high"}:
        raise ValueError(f"Invalid risk_level: {data['risk_level']!r}")
    if not isinstance(data["top_3_merchants"], list):
        raise ValueError("top_3_merchants must be a list")
