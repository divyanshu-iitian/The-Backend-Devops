"""
Unit tests for the Data Cleaning service.
Tests cover: date normalization, amount parsing, deduplication, category fill.
"""
from decimal import Decimal
import pytest

from app.services.cleaner import clean_rows


# ─── Date normalization ────────────────────────────────────────────────────────

def _make_row(**kwargs):
    base = {
        "txn_id": "T001",
        "date": "01-06-2024",
        "merchant": "Amazon",
        "amount": "1500",
        "currency": "inr",
        "status": "success",
        "category": "Shopping",
        "account_id": "ACC001",
        "notes": "",
    }
    base.update(kwargs)
    return base


class TestDateNormalization:
    def test_dd_mm_yyyy(self):
        rows = clean_rows([_make_row(date="15-06-2024")])
        from datetime import date
        assert rows[0]["_date_obj"] == date(2024, 6, 15)

    def test_yyyy_slash_mm_slash_dd(self):
        rows = clean_rows([_make_row(date="2024/06/15")])
        from datetime import date
        assert rows[0]["_date_obj"] == date(2024, 6, 15)

    def test_iso_8601(self):
        rows = clean_rows([_make_row(date="2024-06-15")])
        from datetime import date
        assert rows[0]["_date_obj"] == date(2024, 6, 15)

    def test_invalid_date_returns_none(self):
        rows = clean_rows([_make_row(date="not-a-date")])
        assert rows[0]["_date_obj"] is None


# ─── Amount parsing ────────────────────────────────────────────────────────────

class TestAmountParsing:
    def test_plain_number(self):
        rows = clean_rows([_make_row(amount="1500.50")])
        assert rows[0]["_amount_obj"] == Decimal("1500.50")

    def test_dollar_sign_stripped(self):
        rows = clean_rows([_make_row(amount="$299.99")])
        assert rows[0]["_amount_obj"] == Decimal("299.99")

    def test_comma_stripped(self):
        rows = clean_rows([_make_row(amount="1,500")])
        assert rows[0]["_amount_obj"] == Decimal("1500")

    def test_empty_amount_returns_none(self):
        rows = clean_rows([_make_row(amount="")])
        assert rows[0]["_amount_obj"] is None


# ─── Category fill ─────────────────────────────────────────────────────────────

class TestCategoryFill:
    def test_empty_category_filled_with_uncategorised(self):
        rows = clean_rows([_make_row(category="")])
        assert rows[0]["category"] == "Uncategorised"

    def test_existing_category_preserved(self):
        rows = clean_rows([_make_row(category="Food")])
        assert rows[0]["category"] == "Food"


# ─── Field normalization ───────────────────────────────────────────────────────

class TestFieldNormalization:
    def test_currency_uppercased(self):
        rows = clean_rows([_make_row(currency="inr")])
        assert rows[0]["currency"] == "INR"

    def test_status_uppercased(self):
        rows = clean_rows([_make_row(status="success")])
        assert rows[0]["status"] == "SUCCESS"


# ─── Deduplication ────────────────────────────────────────────────────────────

class TestDeduplication:
    def test_exact_duplicate_removed(self):
        row = _make_row()
        rows = clean_rows([row, row])
        assert len(rows) == 1

    def test_different_rows_kept(self):
        row1 = _make_row(txn_id="T001", merchant="Amazon")
        row2 = _make_row(txn_id="T002", merchant="Flipkart")
        rows = clean_rows([row1, row2])
        assert len(rows) == 2
