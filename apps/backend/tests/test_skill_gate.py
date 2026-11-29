"""Skill gate (192, floor of 2 shared since 194) + 35/40/10/10/5 weights."""
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.api.v1.matches import _rows_to_match_results
from app.schemas.jobs import Job
from app.schemas.matching import V2_BUCKET_CAPS, MatchResult
from app.services.matching import normalize_rpc_match_row
from app.services.matching_weights_copy import MATCH_WEIGHTS
from app.services.skill_gate import (
    filter_rows_by_skill_gate,
    passes_skill_gate,
    skill_counts_for_row,
    stored_row_passes_gate,
)

SQL = (
    Path(__file__).parent.parent.parent.parent
    / "infra" / "supabase" / "migrations" / "194_gate_min_two_skills_floor.sql"
).read_text()


def _job_embed(names):
    return [{"skills": {"name": n}} for n in names]


def _row(matched, listed=None, status="new", **extra):
    job = {"id": "j1", "title": "Analyst", "description": "d", "source": "manual",
           "posted_at": "2025-01-01T00:00:00Z", "is_active": True}
    if listed is not None:
        job["job_skills"] = _job_embed(listed)
    return {"id": "m1", "job_id": "j1", "score": 70, "status": status,
            "matched_skills": matched, "created_at": "2025-01-01T00:00:00Z",
            "jobs": job, **extra}


# --- gate rule (owner's examples) ---------------------------------------
def test_owner_example_5_shared_of_15_matches():
    assert passes_skill_gate(5, 15)


def test_owner_example_2_shared_of_15_does_not_match():
    assert not passes_skill_gate(2, 15)  # 13% and < 3


def test_owner_example_2_shared_of_5_is_40_percent_matches():
    assert passes_skill_gate(2, 5)


def test_no_job_skills_with_3_text_matches_matches():
    assert passes_skill_gate(3, None)
    assert passes_skill_gate(3, 0)


def test_no_job_skills_with_2_matches_does_not():
    assert not passes_skill_gate(2, None)


def test_one_shared_skill_never_passes():
    assert not passes_skill_gate(1, 1)    # 1 of 1 (100%) used to pass
    assert not passes_skill_gate(1, 2)
    assert not passes_skill_gate(1, 3)
    assert not passes_skill_gate(1, None)


def test_two_of_five_matches_two_of_ten_does_not_three_of_fifteen_does():
    assert passes_skill_gate(2, 5)        # 40%
    assert not passes_skill_gate(2, 10)   # 20%
    assert not passes_skill_gate(2, 7)    # 28.6%
    assert passes_skill_gate(2, 6)        # 33%
    assert passes_skill_gate(3, 15)       # 3 shared always enough


def test_exactly_30_percent_boundary():
    assert passes_skill_gate(3, 10)   # >= 3 anyway
    assert passes_skill_gate(2, 6)    # 33%
    assert not passes_skill_gate(1, 4)  # 25%, and a single skill never passes
    assert passes_skill_gate(3, 100)  # 3 shared always enough
    assert not passes_skill_gate(0, 5)


# --- stored-row gate -------------------------------------------------------
def test_generic_skills_do_not_count():
    row = _row(["Microsoft Office", "Communication", "Excel", "SQL"],
               listed=["Microsoft Office", "Communication", "Excel", "SQL", "Python",
                       "Tableau", "Power BI", "R", "Stata", "SPSS"])
    # shared non-generic = 2 of 8 non-generic listed (25%) -> fails
    assert skill_counts_for_row(row) == (2, 8)
    assert not stored_row_passes_gate(row)


def test_union_is_deduplicated():
    row = _row(["Excel", "excel", "SQL", "Python"], listed=["Excel"] * 2 + ["Z"] * 1)
    assert skill_counts_for_row(row)[0] == 3


def test_saved_and_applied_are_never_hidden():
    for status in ("saved", "applied"):
        assert stored_row_passes_gate(_row([], listed=["a", "b"], status=status))
    assert not stored_row_passes_gate(_row([], listed=["a", "b"], status="new"))


def test_filter_rows_keeps_only_passing():
    good = _row(["a", "b", "c"], listed=["a", "b", "c", "d", "e", "f", "g"])
    bad = _row(["a"], listed=[f"s{i}" for i in range(15)])
    assert filter_rows_by_skill_gate([good, bad]) == [good]


def test_internship_follows_same_gate():
    row = _row(["a"], listed=[f"s{i}" for i in range(10)])
    row["jobs"]["employment_type"] = "internship"
    assert not stored_row_passes_gate(row)


def test_rows_to_match_results_hides_failing_and_exposes_counts():
    good = _row(["a", "b", "c", "d", "e"], listed=[f"s{i}" for i in range(15)] + ["a", "b", "c", "d", "e"])
    bad = _row(["a", "b"], listed=[f"s{i}" for i in range(15)])
    bad["id"], bad["job_id"] = "m2", "j2"
    bad["jobs"] = {**bad["jobs"], "id": "j2", "title": "Other", "apply_url": "https://x.test/2"}
    results = _rows_to_match_results([good, bad], None)
    assert len(results) == 1
    assert results[0].skills_matched_count == 5
    assert results[0].job_skills_total == 20
    assert results[0].model_dump()["job_skills_total"] == 20


# --- new fields -------------------------------------------------------------
def test_normalize_rpc_row_passes_counts_through():
    out = normalize_rpc_match_row({"job_id": "j", "score": 70, "skills_matched_count": 5,
                                   "job_skills_total": 15})
    assert (out["skills_matched_count"], out["job_skills_total"]) == (5, 15)
    unknown = normalize_rpc_match_row({"job_id": "j", "score": 70, "skills_matched_count": 3,
                                       "job_skills_total": None})
    assert unknown["job_skills_total"] is None


def test_match_result_fields_nullable():
    job = Job(id="j", title="t", description="d", source="manual",
              posted_at=datetime(2025, 1, 1, tzinfo=timezone.utc))
    m = MatchResult.from_rpc_row(job=job, row={"job_id": "j", "score": 60,
                                               "skills_matched_count": 4})
    assert m.skills_matched_count == 4 and m.job_skills_total is None


# --- weights ------------------------------------------------------------------
def test_weights_sum_to_100_and_match_owner_decision():
    assert MATCH_WEIGHTS == {"semantic": 35, "skills": 40, "experience": 10,
                             "location": 10, "recency": 5}
    assert sum(MATCH_WEIGHTS.values()) == 100


def test_bucket_caps_accept_old_and_new_rows():
    # semantic 50 (pre-192) and skills 40 (192) must both classify as buckets
    assert V2_BUCKET_CAPS[0] >= 50 and V2_BUCKET_CAPS[1] >= 40


def test_migration_192_pins_weights_gate_and_columns():
    assert ") * 35)::REAL" in SQL and ") * 40" in SQL
    assert "* 10" in SQL
    assert "Semantic %s/35, skills %s/40, experience %s/10, location %s/10, recency %s/5." in SQL
    assert "cardinality(sh.shared) >= 3" in SQL
    assert "cardinality(sh.shared) >= 2" in SQL
    assert "0.30 * sh.total" in SQL
    assert "skills_matched_count INTEGER" in SQL and "job_skills_total     INTEGER" in SQL
    assert "NULLIF(sh.total, 0)" in SQL
    assert "is_non_job_title(j.title" in SQL
    assert "GRANT EXECUTE ON FUNCTION public.match_jobs_for_user(uuid, real, integer)" in SQL
    assert "DROP FUNCTION IF EXISTS public.match_jobs_for_user(uuid, real, integer);" in SQL
