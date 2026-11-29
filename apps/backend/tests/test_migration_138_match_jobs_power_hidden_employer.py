"""Pin migration 138: POWER(5) semantic scoring must keep the 071 hidden-employer
filter and the 090 search_path hardening.

Regression context: 137 (CREATE OR REPLACE from the 060-era body) re-applied the
POWER(5) semantic scale but dropped 071's hidden-employer WHERE clause and reset
the search_path set by 090. 138 restores both while keeping POWER(5). This test
locks in that the latest match_jobs_for_user definition has all three.
"""
from pathlib import Path

MIGRATIONS_DIR = (
    Path(__file__).parent.parent.parent.parent / "infra" / "supabase" / "migrations"
)
MIGRATION_138 = MIGRATIONS_DIR / "138_match_jobs_power_semantic_with_hidden_employer.sql"


def test_migration_138_exists():
    assert MIGRATION_138.exists(), f"Migration 138 missing at {MIGRATION_138}"


def test_migration_138_keeps_power5_semantic():
    sql = MIGRATION_138.read_text()
    compact = "".join(sql.split())
    # POWER(GREATEST(0, 1 - distance), 5) * 50 — the anisotropy penalty from 137.
    assert (
        "POWER(GREATEST(0::REAL,(1-(j.embedding<=>v_user_embedding))),5)*50" in compact
    )


def test_migration_138_restores_hidden_employer_filter():
    sql = MIGRATION_138.read_text()
    assert "hidden_employer_name" in sql
    assert "v_hidden_employer" in sql
    # The WHERE clause that excludes the user's current employer.
    assert "POSITION(LOWER(v_hidden_employer) IN LOWER(TRIM(j.company)))" in sql


def test_migration_138_repins_search_path():
    sql = MIGRATION_138.read_text()
    assert "SET search_path = public, pg_catalog" in sql


def test_migration_194_is_latest_match_jobs_definition():
    """The intended definition must out-number every other migration that
    (re)defines the function, so it is the one that actually applies.

    166 recalibrated the semantic term after the 137/138 POWER(sim,5) curve
    suppressed every real match below the display threshold (2026-07-02
    incident). 177 fixed NULL-experience = perfect fit and exact-equality
    location scoring (2026-07-06 audit). 178 reweighted skills/experience
    (25/10) and added the sem_score >= 10 relevance gate after measuring
    the 50-60 junk band on prod. 181 made the skills term IDF-weighted (rare
    skills weigh more) via the skill_idf materialized view. 182 retuned the
    semantic ramp (0.60/0.12) for the typed (RETRIEVAL_DOCUMENT/QUERY)
    embeddings shipped by the #10 activation. 188 added the text-overlap
    skills fallback (job_skills empty/sparse) and non-job exclusion. 192 added
    the skill gate (3+ shared skills or 30% of listed) and 35/40/10/10/5
    weights. 193 is a pure performance rewrite of 192 (57014 statement
    timeouts: user terms built once, MATERIALIZED candidate/text stages,
    semantic gate before the text overlap). 194 raised the gate floor (3+
    shared, or 2+ shared and 30% of listed) and fixed the sparse-job skills
    ratio. Bump this constant deliberately
    whenever the function is redefined — it exists to catch accidental
    lower-numbered overrides.
    """
    defining = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        text = path.read_text()
        if "FUNCTION public.match_jobs_for_user(" in text and (
            "CREATE OR REPLACE FUNCTION public.match_jobs_for_user("
            in text
            or "CREATE FUNCTION public.match_jobs_for_user(" in text
        ):
            defining.append(path.name)
    prefixes = sorted(int(name.split("_", 1)[0]) for name in defining)
    assert prefixes, "no migration defines match_jobs_for_user"
    assert max(prefixes) == 194, (
        f"194 must be the highest match_jobs_for_user definition; found {defining}"
    )
