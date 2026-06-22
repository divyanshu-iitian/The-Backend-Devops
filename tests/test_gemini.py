"""
Unit tests for Gemini service (mock mode & fallback behaviour).
No real API calls are made — MOCK_GEMINI is forced True via monkeypatching.
"""
import pytest

from unittest.mock import patch, MagicMock
from app.services.gemini import classify_batch, generate_narrative, _strip_fences


# ─── _strip_fences ─────────────────────────────────────────────────────────────

class TestStripFences:
    def test_strips_json_fence(self):
        raw = "```json\n[{\"a\": 1}]\n```"
        assert _strip_fences(raw) == '[{"a": 1}]'

    def test_strips_plain_fence(self):
        raw = "```\n[{\"a\": 1}]\n```"
        assert _strip_fences(raw) == '[{"a": 1}]'

    def test_no_fence_unchanged(self):
        raw = '[{"a": 1}]'
        assert _strip_fences(raw) == '[{"a": 1}]'


# ─── classify_batch (mock mode) ───────────────────────────────────────────────

class TestClassifyBatchMock:
    def test_known_merchant_mapped(self, monkeypatch):
        monkeypatch.setattr("app.services.gemini.settings.MOCK_GEMINI", True)
        rows = [{"merchant": "Swiggy", "_amount_obj": None}]
        result = classify_batch(rows, job_id="test-job", batch_index=0)
        assert result[0]["llm_category"] == "Food"
        assert result[0]["llm_failed"] is False

    def test_unknown_merchant_maps_to_other(self, monkeypatch):
        monkeypatch.setattr("app.services.gemini.settings.MOCK_GEMINI", True)
        rows = [{"merchant": "RandomShop", "_amount_obj": None}]
        result = classify_batch(rows, job_id="test-job", batch_index=0)
        assert result[0]["llm_category"] == "Other"

    def test_all_known_merchants_in_mock(self, monkeypatch):
        monkeypatch.setattr("app.services.gemini.settings.MOCK_GEMINI", True)
        merchants = {
            "Swiggy": "Food", "Zomato": "Food",
            "Amazon": "Shopping", "Flipkart": "Shopping",
            "IRCTC": "Travel", "MakeMyTrip": "Travel",
            "Ola": "Transport", "Jio Recharge": "Utilities",
            "BookMyShow": "Entertainment", "HDFC ATM": "Cash Withdrawal",
        }
        for merchant, expected_cat in merchants.items():
            rows = [{"merchant": merchant, "_amount_obj": None}]
            result = classify_batch(rows, "job", 0)
            assert result[0]["llm_category"] == expected_cat, f"Failed for {merchant}"


# ─── classify_batch (real mode — Gemini call failure → llm_failed) ─────────────

class TestClassifyBatchRealModeFallback:
    def test_gemini_exception_sets_llm_failed(self, monkeypatch):
        monkeypatch.setattr("app.services.gemini.settings.MOCK_GEMINI", False)
        monkeypatch.setattr("app.services.gemini.settings.GEMINI_API_KEY", "fake-key")

        # Patch _call_gemini to raise an exception
        with patch("app.services.gemini._call_gemini", side_effect=Exception("API error")):
            rows = [{"merchant": "Swiggy", "_amount_obj": None}]
            result = classify_batch(rows, "job", 0)
            assert result[0]["llm_failed"] is True
            assert result[0]["llm_category"] is None


# ─── generate_narrative (mock mode) ──────────────────────────────────────────

class TestGenerateNarrativeMock:
    def test_returns_required_keys(self, monkeypatch):
        monkeypatch.setattr("app.services.gemini.settings.MOCK_GEMINI", True)
        stats = {
            "totals": {"INR": 5000.0},
            "top_merchants": {"Amazon": 3000, "Swiggy": 2000},
            "anomaly_count": 2,
        }
        result = generate_narrative(stats, "job-1")
        assert result is not None
        assert "total_spend_by_currency" in result
        assert "top_3_merchants" in result
        assert "narrative" in result
        assert result["risk_level"] in {"low", "medium", "high"}

    def test_top_merchants_list_max_3(self, monkeypatch):
        monkeypatch.setattr("app.services.gemini.settings.MOCK_GEMINI", True)
        stats = {
            "totals": {},
            "top_merchants": {"A": 100, "B": 90, "C": 80, "D": 70},
            "anomaly_count": 0,
        }
        result = generate_narrative(stats, "job-1")
        assert len(result["top_3_merchants"]) <= 3
