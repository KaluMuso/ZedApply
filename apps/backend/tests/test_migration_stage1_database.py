"""Stage 1 database remediation guards (AUDIT_2026_06_24.md C1/C2/C3/H8).

These are static-text assertions over the migration SQL files. CI has no live
database, so they pin the intended SQL the same way test_migration_060 does.

C1 (anisotropy scoring) is satisfied by migration 138 on master
(138_match_jobs_power_semantic_with_hidden_employer.sql) — see also
test_migration_138_match_jobs_power_hidden_employer.py. Stage 1 no longer ships a
separate 136_restore file because that prefix collides with 136_match_tenders.
"""
from pathlib import Path

MIGRATIONS = (
    Path(__file__).parent.parent.parent.parent / "infra" / "supabase" / "migrations"
)


def _read(name: str) -> str:
    return (MIGRATIONS / name).read_text()


# ── C1: POWER(5) anisotropy scoring (delivered by 138 on master) ───────────

M138_SCORING = "138_match_jobs_power_semantic_with_hidden_employer.sql"


def test_c1_migration_138_exists():
    assert (MIGRATIONS / M138_SCORING).exists()


def test_c1_uses_power_5_semantic():
    sql = _read(M138_SCORING)
    compact = "".join(sql.split())
    assert (
        "POWER(GREATEST(0::REAL,(1-(j.embedding<=>v_user_embedding))),5)*50"
        in compact
    )


def test_c1_does_not_use_linear_semantic_in_final_migration():
    sql = _read(M138_SCORING)
    assert "(1 - (j.embedding <=> v_user_embedding)) * 50" not in sql


def test_c1_preserves_hidden_employer_filter():
    sql = _read(M138_SCORING)
    assert "v_hidden_employer" in sql
    assert "POSITION(LOWER(v_hidden_employer) IN LOWER(TRIM(j.company)))" in sql


def test_c1_preserves_legacy_alias_columns():
    sql = _read(M138_SCORING)
    for col in ("vector_score", "skill_score", "bonus_score", "final_score"):
        assert col in sql


def test_c1_preserves_weights_and_floor():
    sql = _read(M138_SCORING)
    assert "* 20" in sql  # skills
    assert "* 15" in sql  # experience
    assert "THEN 10" in sql  # location
    assert "* 5" in sql  # recency
    assert ">= 35" in sql  # hard floor


def test_c1_preserves_signature():
    sql = _read(M138_SCORING)
    assert "p_user_id    UUID" in sql
    assert "p_min_score  REAL    DEFAULT 50.0" in sql
    assert "p_limit      INTEGER DEFAULT 50" in sql


def test_c1_repins_search_path():
    sql = _read(M138_SCORING)
    assert "SET search_path = public, pg_catalog" in sql


def test_dead_061_fix_removed():
    assert not (MIGRATIONS / "061_fix_semantic_scoring_scale.sql").exists()


def test_dead_136_restore_removed():
    """Stage 1's 136_restore collided with 136_match_tenders; C1 uses 138."""
    assert not (MIGRATIONS / "136_restore_anisotropy_semantic_scoring.sql").exists()


# ── C3: 139 defines is_admin() ─────────────────────────────────────────────

M139_ADMIN = "139_define_is_admin_and_review_policies.sql"


def test_139_defines_is_admin():
    sql = _read(M139_ADMIN)
    assert "CREATE OR REPLACE FUNCTION public.is_admin()" in sql
    assert "SECURITY DEFINER" in sql
    assert "SET search_path = public, pg_catalog" in sql


def test_139_is_admin_checks_roles():
    sql = _read(M139_ADMIN)
    assert "'admin', 'superadmin'" in sql
    assert "auth.uid()" in sql


def test_139_recreates_review_policy_idempotently():
    sql = _read(M139_ADMIN)
    assert 'DROP POLICY IF EXISTS "Admins can manage admin_review_actions"' in sql
    assert "public.is_admin()" in sql


# ── C2: 140 creates jobs.dedupe_key + index ────────────────────────────────

M140_DEDUPE = "140_add_jobs_dedupe_key.sql"


def test_140_adds_column_and_index():
    sql = _read(M140_DEDUPE)
    assert "ADD COLUMN IF NOT EXISTS dedupe_key" in sql
    assert "CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_dedupe_key_active" in sql
    assert "WHERE is_active = true" in sql


def test_140_backfill_matches_107_formula():
    sql = _read(M140_DEDUPE)
    assert "lower(" in sql
    assert "|| '|' || coalesce(company, '')" in sql
    assert "|| '|' || coalesce(location, '')" in sql


# ── H8: 141 guards pg_cron scheduling ──────────────────────────────────────

M141_CRON = "141_guard_expired_jobs_cron.sql"


def test_141_guards_pg_cron_presence():
    sql = _read(M141_CRON)
    assert "pg_extension WHERE extname = 'pg_cron'" in sql
    assert "zedcv-deactivate-expired-jobs" in sql
    assert "30 2 * * *" in sql


# ── no NEW migration prefix collisions ─────────────────────────────────────

_ALLOWLISTED_LEGACY_COLLISIONS = {"063", "074", "122"}


def test_no_new_migration_prefix_collisions():
    prefixes: dict[str, list[str]] = {}
    for f in MIGRATIONS.glob("*.sql"):
        prefix = f.name.split("_", 1)[0]
        prefixes.setdefault(prefix, []).append(f.name)
    collisions = {p: names for p, names in prefixes.items() if len(names) > 1}
    new_collisions = {
        p: names
        for p, names in collisions.items()
        if p not in _ALLOWLISTED_LEGACY_COLLISIONS
    }
    assert not new_collisions, f"Unexpected new prefix collisions: {new_collisions}"
