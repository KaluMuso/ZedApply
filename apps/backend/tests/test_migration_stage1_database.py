"""Stage 1 database remediation guards (AUDIT_2026_06_24.md C1/C2/C3/H8).

These are static-text assertions over the migration SQL files. CI has no live
database, so they pin the intended SQL the same way test_migration_060 does.
"""
from pathlib import Path

MIGRATIONS = (
    Path(__file__).parent.parent.parent.parent / "infra" / "supabase" / "migrations"
)


def _read(name: str) -> str:
    return (MIGRATIONS / name).read_text()


# ── C1: 136 restores POWER(5) anisotropy semantic scoring ──────────────────

M136 = "136_restore_anisotropy_semantic_scoring.sql"


def test_136_exists():
    assert (MIGRATIONS / M136).exists()


def test_136_uses_power_5_semantic():
    sql = _read(M136)
    assert "POWER(" in sql
    # similarity raised to the 5th power, scaled by 50
    assert "GREATEST(0::REAL, (1 - (j.embedding <=> v_user_embedding)))" in sql
    # the exponent 5 and the * 50 scale both appear in the semantic block
    power_idx = sql.find("POWER(")
    block = sql[power_idx : power_idx + 200]
    assert "5" in block and "* 50" in block


def test_136_does_not_use_linear_semantic():
    sql = _read(M136)
    # the buggy linear form from 071 must not be present
    assert "(1 - (j.embedding <=> v_user_embedding)) * 50" not in sql


def test_136_preserves_hidden_employer_filter():
    sql = _read(M136)
    assert "v_hidden_employer" in sql
    assert "POSITION(LOWER(v_hidden_employer) IN LOWER(TRIM(j.company)))" in sql


def test_136_preserves_legacy_alias_columns():
    sql = _read(M136)
    for col in ("vector_score", "skill_score", "bonus_score", "final_score"):
        assert col in sql


def test_136_preserves_weights_and_floor():
    sql = _read(M136)
    assert "* 20" in sql  # skills
    assert "* 15" in sql  # experience
    assert "THEN 10" in sql  # location
    assert "* 5" in sql  # recency
    assert ">= 35" in sql  # hard floor


def test_136_preserves_signature():
    sql = _read(M136)
    assert "p_user_id    UUID" in sql
    assert "p_min_score  REAL    DEFAULT 50.0" in sql
    assert "p_limit      INTEGER DEFAULT 50" in sql


def test_136_repins_search_path():
    sql = _read(M136)
    assert "SET search_path = public, pg_catalog" in sql


def test_136_drops_before_create():
    sql = _read(M136)
    drop_idx = sql.find("DROP FUNCTION IF EXISTS public.match_jobs_for_user")
    create_idx = sql.find("CREATE FUNCTION public.match_jobs_for_user")
    assert drop_idx >= 0 and create_idx > drop_idx


def test_dead_061_fix_removed():
    assert not (MIGRATIONS / "061_fix_semantic_scoring_scale.sql").exists()


# ── C3: 137 defines is_admin() ─────────────────────────────────────────────

M137 = "137_define_is_admin_and_review_policies.sql"


def test_137_defines_is_admin():
    sql = _read(M137)
    assert "CREATE OR REPLACE FUNCTION public.is_admin()" in sql
    assert "SECURITY DEFINER" in sql
    assert "SET search_path = public, pg_catalog" in sql


def test_137_is_admin_checks_roles():
    sql = _read(M137)
    assert "'admin', 'superadmin'" in sql
    assert "auth.uid()" in sql


def test_137_recreates_review_policy_idempotently():
    sql = _read(M137)
    assert 'DROP POLICY IF EXISTS "Admins can manage admin_review_actions"' in sql
    assert "public.is_admin()" in sql


# ── C2: 138 creates jobs.dedupe_key + index ────────────────────────────────

M138 = "138_add_jobs_dedupe_key.sql"


def test_138_adds_column_and_index():
    sql = _read(M138)
    assert "ADD COLUMN IF NOT EXISTS dedupe_key" in sql
    assert "CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_dedupe_key_active" in sql
    assert "WHERE is_active = true" in sql


def test_138_backfill_matches_107_formula():
    sql = _read(M138)
    # must mirror fn_jobs_set_dedupe_key() in 107
    assert "lower(" in sql
    assert "|| '|' || coalesce(company, '')" in sql
    assert "|| '|' || coalesce(location, '')" in sql


# ── H8: 139 guards pg_cron scheduling ──────────────────────────────────────

M139 = "139_guard_expired_jobs_cron.sql"


def test_139_guards_pg_cron_presence():
    sql = _read(M139)
    assert "pg_extension WHERE extname = 'pg_cron'" in sql
    assert "zedcv-deactivate-expired-jobs" in sql
    assert "30 2 * * *" in sql


# ── C2: no NEW migration prefix collisions ─────────────────────────────────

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
