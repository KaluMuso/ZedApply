"""Pin migration 181: IDF-weighted skills score.

178 made skills the discriminator (25/100) but weighted every required skill
equally. 181 weights each by inverse document frequency (rare skills weigh
more) via a skill_idf materialized view, keeping the component bounded 0..25.
Applied + verified live: skill_idf has 2428 rows (idf 1.80–5.91) and the RPC
returns non-linear skills scores (1 matched skill -> 1.48, 2 -> 5.59).
"""
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "infra" / "supabase" / "migrations"
MIGRATION_181 = MIGRATIONS_DIR / "181_skill_idf_weighting.sql"


def _sql() -> str:
    return MIGRATION_181.read_text()


def test_migration_181_exists():
    assert MIGRATION_181.exists(), f"Migration 181 missing at {MIGRATION_181}"


def test_creates_skill_idf_materialized_view():
    sql = _sql()
    assert "CREATE MATERIALIZED VIEW public.skill_idf" in sql
    # idf = ln((1+active_jobs)/(1+df)) + 1
    assert "ln(" in sql
    # unique index is required for REFRESH ... CONCURRENTLY
    assert "CREATE UNIQUE INDEX idx_skill_idf_skill_id" in sql


def test_refresh_function_and_schedule():
    sql = _sql()
    assert "CREATE OR REPLACE FUNCTION public.refresh_skill_idf()" in sql
    assert "REFRESH MATERIALIZED VIEW CONCURRENTLY public.skill_idf" in sql
    # nightly cron, guarded so a missing pg_cron never fails the migration
    assert "refresh-skill-idf" in sql
    assert "pg_extension WHERE extname = 'pg_cron'" in sql


def test_skills_block_is_idf_weighted():
    sql = _sql()
    # numerator + denominator both SUM idf instead of COUNT(*)
    assert "SUM(COALESCE(idf.idf, 1.0))" in sql
    assert "LEFT JOIN skill_idf idf ON idf.skill_id = js_req.skill_id" in sql
    assert "LEFT JOIN skill_idf idf ON idf.skill_id = js_tot.skill_id" in sql
    # still bounded 0..25 and gated the same as 178
    assert "* 25," in sql
    assert "AND js.sem_score >= 10" in sql
    assert ">= 35" in sql


def test_preserves_signature_and_search_path():
    sql = _sql()
    assert "DROP FUNCTION IF EXISTS public.match_jobs_for_user(uuid, real, integer)" in sql
    assert "CREATE FUNCTION public.match_jobs_for_user(" in sql
    assert sql.count("SET search_path = public, pg_catalog") >= 2
