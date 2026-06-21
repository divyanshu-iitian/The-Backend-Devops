import json
import re
import logging

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.config import settings

logger = logging.getLogger(__name__)

_MOCK_RESPONSE = {
    "category": "General",
    "risk_level": "low",
    "is_anomaly": False,
    "confidence_score": 0.85,
    "summary": "Mock response — set MOCK_GEMINI=false and provide GEMINI_API_KEY for real analysis.",
}

_PROMPT_TEMPLATE = """You are a financial transaction analyst. Analyze the transaction below and respond with ONLY valid JSON.

Required JSON schema:
{{
  "category": "string (e.g. Food & Dining, Travel, Healthcare, Retail, Utilities, Entertainment, Unknown)",
  "risk_level": "low | medium | high",
  "is_anomaly": true | false,
  "confidence_score": 0.0 to 1.0,
  "summary": "1-2 sentence plain English description"
}}

Guidelines:
- risk_level = high if amount > 10000 or merchant is unknown/unusual
- is_anomaly = true if the transaction pattern seems irregular for the category
- confidence_score reflects how certain you are of the classification

Transaction data:
{transaction_json}

Respond with ONLY the JSON object, no markdown, no explanation."""


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _get_client():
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


def analyze_transaction(row: dict) -> dict:
    if settings.MOCK_GEMINI:
        return _MOCK_RESPONSE.copy()

    model = _get_client()
    prompt = _PROMPT_TEMPLATE.format(transaction_json=json.dumps(row, default=str))

    raw = _call_gemini(model, prompt)
    cleaned = _strip_fences(raw)

    result = json.loads(cleaned)

    # Validate required keys exist
    required = {"category", "risk_level", "is_anomaly", "confidence_score", "summary"}
    missing = required - result.keys()
    if missing:
        raise ValueError(f"Gemini response missing keys: {missing}")

    return result
