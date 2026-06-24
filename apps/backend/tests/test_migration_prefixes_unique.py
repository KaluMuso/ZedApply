"""Guard against duplicate Supabase migration version prefixes.

A migration's "version" is the numeric prefix before the first underscore
(e.g. ``136`` in ``136_fix_semantic_scoring_scale.sql``). ``supabase db push``
keys applied migrations on this version. If two files share a version, push
either errors on the duplicate or — when the version is already recorded in
``schema_migrations`` — silently skips the newcomer, so its DDL never reaches
prod. This has bitten this repo repeatedly (see docs/migrations.md: the 043–055
and 064–067 renumbers).

A handful of duplicates are intentional/grandfathered: both files were applied
to prod long ago under the same number. Those are allowlisted below. Any *new*
duplicate prefix is a bug — renumber to the next free sequential slot.
"""
from collections import defaultdict
from pathlib import Path

MIGRATIONS_DIR = (
    Path(__file__).parent.parent.parent.parent
    / "infra"
    / "supabase"
    / "migrations"
)

# Prefixes that legitimately map to two files already applied to prod.
# Do NOT add to this list to silence a freshly-introduced collision — renumber
# the new migration instead.
ALLOWED_DUPLICATE_PREFIXES = {"063", "074", "122"}


def _prefix(name: str) -> str:
    return name.split("_", 1)[0]


def test_no_unexpected_duplicate_migration_prefixes():
    assert MIGRATIONS_DIR.is_dir(), f"migrations dir missing at {MIGRATIONS_DIR}"

    by_prefix: dict[str, list[str]] = defaultdict(list)
    for path in MIGRATIONS_DIR.glob("*.sql"):
        by_prefix[_prefix(path.name)].append(path.name)

    duplicates = {
        prefix: sorted(files)
        for prefix, files in by_prefix.items()
        if len(files) > 1
    }
    unexpected = {
        prefix: files
        for prefix, files in duplicates.items()
        if prefix not in ALLOWED_DUPLICATE_PREFIXES
    }

    assert not unexpected, (
        "Duplicate migration version prefix(es) found — supabase db push will "
        "skip or reject the colliding file. Renumber to the next free slot: "
        f"{unexpected}"
    )


def test_semantic_scoring_fix_migration_is_renumbered():
    """The 061→136 fix must not regress back to a colliding 061 prefix."""
    assert (MIGRATIONS_DIR / "136_fix_semantic_scoring_scale.sql").exists()
    assert not (
        MIGRATIONS_DIR / "061_fix_semantic_scoring_scale.sql"
    ).exists(), "fix migration must not reuse the already-applied 061 prefix"
