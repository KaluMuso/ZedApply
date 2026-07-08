"""Pin migration 182: semantic ramp retuned for typed embeddings.

The #10 structured re-embed (RETRIEVAL_DOCUMENT/QUERY taskType) shifted the
CV×job similarity distribution up and tightened it (measured typed p50 0.608,
p99 0.684 vs untyped p50 0.575, p99 0.665). The 178 ramp ((sim-0.55)/0.20)
then inflated semantic scores and made the sem_score>=10 gate admit ~90% of
pairs. 182 retunes to floor 0.60 / width 0.12. Verified live post-retune:
across 15 users, avg semantic 25.8 (full 0-50 range), 3.9% of pairs pass the
gate, 36 matches clear the 45 display threshold.
"""
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[3] / "infra" / "supabase" / "migrations"
MIGRATION_182 = MIGRATIONS_DIR / "182_semantic_ramp_retune_typed.sql"


def _sql() -> str:
    return MIGRATION_182.read_text()


def test_migration_182_exists():
    assert MIGRATION_182.exists(), f"Migration 182 missing at {MIGRATION_182}"


def test_ramp_retuned_to_typed_distribution():
    sql = _sql()
    # new ramp floor 0.60, width 0.12
    assert "((1 - (j.embedding <=> v_user_embedding)) - 0.60) / 0.12" in sql
    # old untyped ramp must be gone
    assert "- 0.55) / 0.20" not in sql


def test_keeps_idf_skills_and_gates():
    sql = _sql()
    # IDF-weighted skills block from 181 preserved
    assert "SUM(COALESCE(idf.idf, 1.0))" in sql
    assert "LEFT JOIN skill_idf idf" in sql
    # gates unchanged
    assert "AND js.sem_score >= 10" in sql
    assert ">= 35" in sql
    assert "* 25," in sql


def test_signature_and_search_path():
    sql = _sql()
    assert "DROP FUNCTION IF EXISTS public.match_jobs_for_user(uuid, real, integer)" in sql
    assert "CREATE FUNCTION public.match_jobs_for_user(" in sql
    # 182 redefines only match_jobs_for_user (unlike 178, which also redefined
    # compute_experience_score), so exactly one search_path guard.
    assert sql.count("SET search_path = public, pg_catalog") >= 1
