"""
Unit tests for the Anomaly Detection service.
Tests cover: 3× median rule, USD + domestic-only merchant rule.
"""
from decimal import Decimal
import pytest

from app.services.anomaly import detect_anomalies


def _txn(merchant="Amazon", amount="100", currency="INR", account_id="ACC001"):
    return {
        "merchant": merchant,
        "_amount_obj": Decimal(amount),
        "currency": currency,
        "account_id": account_id,
    }


class TestMedianRule:
    def test_amount_above_3x_median_is_anomaly(self):
        rows = [
            _txn(amount="100"),
            _txn(amount="100"),
            _txn(amount="100"),
            _txn(amount="700"),  # 7× median → anomaly
        ]
        result = detect_anomalies(rows)
        # Only the 700 row should be flagged
        flagged = [r for r in result if r["is_anomaly"]]
        assert len(flagged) == 1
        assert Decimal("700") == flagged[0]["_amount_obj"]

    def test_amount_exactly_3x_median_not_anomaly(self):
        # median = 100, threshold = 300; amount must be STRICTLY > 300
        rows = [
            _txn(amount="100"),
            _txn(amount="100"),
            _txn(amount="300"),  # exactly 3× — not an anomaly
        ]
        result = detect_anomalies(rows)
        assert not any(r["is_anomaly"] for r in result)

    def test_normal_amounts_not_flagged(self):
        rows = [_txn(amount="200"), _txn(amount="250"), _txn(amount="220")]
        result = detect_anomalies(rows)
        assert not any(r["is_anomaly"] for r in result)


class TestDomesticMerchantUSDRule:
    def test_usd_swiggy_is_anomaly(self):
        rows = [_txn(merchant="Swiggy", currency="USD")]
        result = detect_anomalies(rows)
        assert result[0]["is_anomaly"] is True
        assert "domestic-only merchant" in result[0]["anomaly_reason"]

    def test_inr_swiggy_not_anomaly(self):
        rows = [_txn(merchant="Swiggy", currency="INR")]
        result = detect_anomalies(rows)
        assert result[0]["is_anomaly"] is False

    def test_usd_amazon_not_anomaly_by_domestic_rule(self):
        # Amazon is not domestic-only, so no domestic-rule anomaly
        rows = [_txn(merchant="Amazon", currency="USD", amount="50")]
        result = detect_anomalies(rows)
        # Should not be flagged by domestic rule (may still be flagged by median rule)
        reasons = result[0].get("anomaly_reason") or ""
        assert "domestic-only merchant" not in reasons

    @pytest.mark.parametrize("merchant", [
        "Swiggy", "Zomato", "Ola", "IRCTC",
        "Jio Recharge", "BookMyShow", "HDFC ATM",
    ])
    def test_all_domestic_only_merchants_flagged_with_usd(self, merchant):
        rows = [_txn(merchant=merchant, currency="USD")]
        result = detect_anomalies(rows)
        assert result[0]["is_anomaly"] is True


class TestAnomalyReason:
    def test_reason_set_when_anomaly(self):
        rows = [_txn(merchant="Swiggy", currency="USD")]
        result = detect_anomalies(rows)
        assert result[0]["anomaly_reason"] is not None
        assert len(result[0]["anomaly_reason"]) > 0

    def test_reason_none_when_normal(self):
        rows = [_txn()]
        result = detect_anomalies(rows)
        assert result[0]["anomaly_reason"] is None

    def test_double_anomaly_both_reasons_included(self):
        """A row that is both > 3× median AND USD + domestic gets both reasons."""
        rows = [
            _txn(amount="100"),
            _txn(amount="100"),
            _txn(merchant="Swiggy", currency="USD", amount="1000"),  # both rules
        ]
        result = detect_anomalies(rows)
        flagged = [r for r in result if r["is_anomaly"]]
        assert len(flagged) == 1
        assert ";" in flagged[0]["anomaly_reason"]  # two reasons joined by ";"
