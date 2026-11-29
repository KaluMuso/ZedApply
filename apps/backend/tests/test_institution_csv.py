"""Tests for cohort CSV phone normalization."""
from app.services.institution_csv import normalize_zambian_phone, iter_cohort_csv_rows


def test_normalize_zambian_phone_formats():
    assert normalize_zambian_phone("0970000000") == "+260970000000"
    assert normalize_zambian_phone("260970000000") == "+260970000000"
    assert normalize_zambian_phone("+260970000000") == "+260970000000"
    assert normalize_zambian_phone("invalid") is None


def test_iter_cohort_csv_rows():
    raw = b"Phone,Email,Full Name\n0970000000,alice@example.com,Alice Bwalya\n"
    results = list(iter_cohort_csv_rows(raw))
    assert len(results) == 1
    row_num, row = results[0]
    assert row_num == 2
    assert row.phone == "+260970000000"
    assert row.full_name == "Alice Bwalya"
