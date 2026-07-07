"""Digest match rows must carry real job titles — not 'Role at Company'.

The matching RPC returns job_id + scores only; the digest formatters read
job_title/job_company. Regression for the 2026-07-07 digest that listed
'1. Role at Company (52% match)' three times.
"""
from unittest.mock import MagicMock

from app.services.daily_digest import _attach_job_labels


def _supabase_with_jobs(rows):
    supabase = MagicMock()
    execute = supabase.table.return_value.select.return_value.in_.return_value.execute
    execute.return_value = MagicMock(data=rows)
    return supabase


def test_attach_job_labels_fills_title_and_company():
    matches = [{"job_id": "j1", "final_score": 52.0}]
    supabase = _supabase_with_jobs([{"id": "j1", "title": "Accountant", "company": "FNB"}])
    out = _attach_job_labels(matches, supabase)
    assert out[0]["job_title"] == "Accountant"
    assert out[0]["job_company"] == "FNB"


def test_attach_job_labels_keeps_existing_values():
    matches = [{"job_id": "j1", "job_title": "Preset", "final_score": 52.0}]
    supabase = _supabase_with_jobs([{"id": "j1", "title": "Other", "company": "FNB"}])
    out = _attach_job_labels(matches, supabase)
    assert out[0]["job_title"] == "Preset"  # setdefault semantics
    assert out[0]["job_company"] == "FNB"


def test_attach_job_labels_fails_open():
    matches = [{"job_id": "j1"}]
    supabase = MagicMock()
    supabase.table.side_effect = RuntimeError("db down")
    out = _attach_job_labels(matches, supabase)
    assert out == matches  # untouched; formatter fallbacks still apply
