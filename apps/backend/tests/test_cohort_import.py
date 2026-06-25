"""Tests for government skills pipeline — cohort CSV import."""
from __future__ import annotations

import pytest

from app.schemas.institutions import normalize_zm_phone
from app.services.cohort_import import parse_cohort_csv


class TestNormalizeZmPhone:
    def test_e164_passthrough(self):
        assert normalize_zm_phone("+260971234567") == "+260971234567"

    def test_local_format(self):
        assert normalize_zm_phone("0971234567") == "+260971234567"

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            normalize_zm_phone("12345")


class TestParseCohortCsv:
    def test_valid_rows(self):
        csv_bytes = (
            "full_name,phone,email,program,trade,year_of_study,skills\n"
            "John Banda,+260971234567,john@example.com,Level 3,Electrical,2,\"wiring,PLC\"\n"
            "Mary Zulu,0977654321,,Certificate,Welding,1,arc welding\n"
        ).encode()
        rows, errors = parse_cohort_csv(csv_bytes)
        assert len(errors) == 0
        assert len(rows) == 2
        assert rows[0]["full_name"] == "John Banda"
        assert rows[0]["phone"] == "+260971234567"
        assert rows[0]["skills"] == ["wiring", "PLC"]
        assert rows[1]["phone"] == "+260977654321"

    def test_missing_required_column(self):
        csv_bytes = b"full_name,email\nJohn,j@x.com\n"
        rows, errors = parse_cohort_csv(csv_bytes)
        assert rows == []
        assert any("phone" in e for e in errors)

    def test_invalid_phone_row_skipped(self):
        csv_bytes = b"full_name,phone\nJane,invalid\n"
        rows, errors = parse_cohort_csv(csv_bytes)
        assert rows == []
        assert len(errors) == 1
