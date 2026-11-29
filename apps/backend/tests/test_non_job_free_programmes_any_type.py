"""Migration 198: free courses/programmes are non-jobs regardless of type."""
from pathlib import Path

import pytest

from app.services.non_job_listing import (
    NON_JOB_TITLE_PATTERN,
    STRONG_NON_JOB_TITLE_PATTERN,
    is_non_job_listing,
)

HIDDEN = [
    ("Consulting 101: Free 3-Month Skills Programme for Graduates", "internship"),
    ("Consulting 101: Free 3-Month Skills Programme for Graduates", None),
    ("Free Online Course in Data Analysis", "internship"),
    ("Excel 101", "apprenticeship"),
    ("Digital Marketing Bootcamp", "internship"),
    ("Free Webinar: Public Budgeting", "industrial_attachment"),
    ("Mastercard Foundation Scholarship 2027", "internship"),
    ("Free Training Programme for Youth", "full_time"),
    ("Leadership Workshop for Graduates", "internship"),
    ("6-Month Skills Programme", "internship"),
]
KEPT = [
    ("Graduate Trainee - Finance", "internship"),
    ("Internship - Data Analyst", "internship"),
    ("Management Trainee Programme", "internship"),
    ("Management Trainee Programme", "full_time"),
    ("Graduate Training Programme - Banking", "internship"),
    ("Apprentice Electrician", "apprenticeship"),
    ("Industrial Attachment - Engineering", "industrial_attachment"),
    ("Accountant", "full_time"),
    ("Free State Province Intern", "internship"),
]


@pytest.mark.parametrize("title,etype", HIDDEN)
def test_hidden(title, etype):
    assert is_non_job_listing(title, etype)


@pytest.mark.parametrize("title,etype", KEPT)
def test_kept(title, etype):
    assert not is_non_job_listing(title, etype)


def test_sql_patterns_match_python():
    sql = (
        Path(__file__).resolve().parents[3]
        / "infra/supabase/migrations/198_non_job_free_programmes_any_type.sql"
    ).read_text()
    assert STRONG_NON_JOB_TITLE_PATTERN in sql
    assert NON_JOB_TITLE_PATTERN in sql
    assert "CREATE OR REPLACE FUNCTION public.is_non_job_title" in sql
    assert "match_jobs_for_user" not in sql.replace("match_jobs_for_user\n", "").split("BEGIN;")[1]
