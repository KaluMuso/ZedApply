"""Pin migration 178: skills/experience reweight + semantic relevance gate.

Measured on prod (2026-07-06): 83% of matches sat at 50-60 where skills
averaged 2.8/20 while real matches averaged 18/20 — skills is the
discriminator; experience/recency were near-constant free points. 178 moves
5 points from experience to skills (50/25/10/10/5) and requires
sem_score >= 10 so nothing surfaces on ancillary points alone.
"""
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "infra" / "supabase" / "migrations"
MIGRATION_178 = MIGRATIONS_DIR / "178_match_scoring_reweight_semantic_gate.sql"


def _sql() -> str:
    return MIGRATION_178.read_text()


def test_migration_178_exists():
    assert MIGRATION_178.exists(), f"Migration 178 missing at {MIGRATION_178}"


def test_migration_178_reweights_skills_and_experience():
    sql = _sql()
    assert "* 25," in sql  # skills 20 -> 25
    assert ") * 10\n" in sql  # experience 15 -> 10
    assert "* 20," not in sql
    assert ") * 15\n" not in sql
    assert "skills %s/25, experience %s/10" in sql  # explanation matches weights


def test_migration_178_adds_semantic_gate():
    sql = _sql()
    assert "AND js.sem_score >= 10" in sql


def test_migration_178_preserves_177_fixes():
    sql = _sql()
    # neutral prior for no-data jobs
    assert "THEN 0.75::REAL" in sql
    # containment location match, both directions
    assert sql.count("POSITION(LOWER(TRIM(") >= 2
    # remote/hybrid award kept
    assert "('remote', 'hybrid')" in sql


def test_migration_178_preserves_structure():
    sql = _sql()
    assert "((1 - (j.embedding <=> v_user_embedding)) - 0.55) / 0.20" in sql
    assert ">= 35" in sql  # hard floor
    assert "DROP FUNCTION IF EXISTS public.match_jobs_for_user" in sql
    assert sql.count("SET search_path = public, pg_catalog") == 2
    assert "COALESCE(j.is_review_required, false) = false" in sql
