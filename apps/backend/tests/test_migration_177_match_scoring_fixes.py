"""Pin migration 177: NULL-experience neutral prior + containment location match.

2026-07-06 matching audit (AUDIT_2026_07_06_MATCHING.md):
  F2 — compute_experience_score(user, NULL, NULL) returned 1.0, so jobs with
       no experience data collected the full 15 points and out-ranked real,
       well-specified jobs. 177 makes the no-data case a neutral 0.75.
  F3 — location scored by exact string equality only ('lusaka' vs
       'lusaka, zambia' = 0 points), while remote/hybrid always got 10.
       177 awards the 10 points on case-insensitive bidirectional containment.

177 must preserve everything else from 166 verbatim: calibrated semantic
ramp, weights, hard floor 35, hidden-employer filter, signature, legacy
aliases, and the 090 search_path pin.
"""
from pathlib import Path

MIGRATIONS_DIR = (
    Path(__file__).parent.parent.parent.parent / "infra" / "supabase" / "migrations"
)
MIGRATION_177 = (
    MIGRATIONS_DIR / "177_match_scoring_null_experience_and_location.sql"
)


def _sql() -> str:
    return MIGRATION_177.read_text()


def test_migration_177_exists():
    assert MIGRATION_177.exists(), f"Migration 177 missing at {MIGRATION_177}"


def test_migration_177_null_experience_is_neutral_not_perfect():
    sql = _sql()
    compact = "".join(sql.split())
    assert (
        "WHENp_job_min_yearsISNULLANDp_job_max_yearsISNULLTHEN0.75::REAL" in compact
    ), "both-NULL experience must score neutral 0.75, not perfect 1.0"


def test_migration_177_experience_keeps_penalty_band():
    sql = _sql()
    # Under/over-qualified penalty floor of 0.5 must survive.
    assert "GREATEST(" in sql
    assert "0.5::REAL" in sql
    # Requirements met still a perfect fit.
    assert "ELSE 1.0::REAL" in sql


def test_migration_177_location_uses_containment_both_directions():
    sql = _sql()
    assert (
        "POSITION(LOWER(TRIM(v_user_location)) IN LOWER(TRIM(j.location))) > 0" in sql
    )
    assert (
        "POSITION(LOWER(TRIM(j.location)) IN LOWER(TRIM(v_user_location))) > 0" in sql
    )
    # Exact-equality-only comparison must be gone from the location term.
    assert "LOWER(TRIM(v_user_location)) = LOWER(TRIM(j.location))" not in sql


def test_migration_177_location_keeps_remote_hybrid_award():
    sql = _sql()
    assert "'remote', 'hybrid'" in sql


def test_migration_177_keeps_calibrated_semantic_ramp():
    sql = _sql()
    compact = "".join(sql.split())
    assert "((1-(j.embedding<=>v_user_embedding))-0.55)/0.20" in compact


def test_migration_177_keeps_weights_floor_and_filters():
    sql = _sql()
    assert "* 20" in sql  # skills
    assert "* 15" in sql  # experience
    assert "/ 86400.0 / 30.0" in sql  # recency 30-day decay
    assert ">= 35" in sql  # hard floor
    assert "COALESCE(j.is_review_required, false) = false" in sql
    assert "j.closing_date >= CURRENT_DATE" in sql
    assert "j.embedding IS NOT NULL" in sql


def test_migration_177_keeps_hidden_employer_filter():
    sql = _sql()
    assert "hidden_employer_name" in sql
    assert "POSITION(LOWER(v_hidden_employer) IN LOWER(TRIM(j.company)))" in sql


def test_migration_177_repins_search_path_on_both_functions():
    sql = _sql()
    assert sql.count("SET search_path = public, pg_catalog") >= 2, (
        "both compute_experience_score and match_jobs_for_user must re-pin "
        "search_path (090 hardening is lost on DROP + CREATE)"
    )


def test_migration_177_preserves_rpc_signature_and_aliases():
    sql = _sql()
    assert "p_user_id    UUID" in sql
    assert "p_min_score  REAL    DEFAULT 50.0" in sql
    assert "p_limit      INTEGER DEFAULT 50" in sql
    for legacy in ("vector_score", "skill_score", "bonus_score", "final_score"):
        assert legacy in sql


def test_migration_177_drops_match_function_before_create():
    sql = _sql()
    drop_idx = sql.find("DROP FUNCTION IF EXISTS public.match_jobs_for_user")
    create_idx = sql.find("CREATE FUNCTION public.match_jobs_for_user")
    assert drop_idx >= 0 and create_idx > drop_idx
