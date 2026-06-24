#!/bin/bash
# Pre-commit hook content — symlink to .git/hooks/pre-commit or call from a husky setup.
#
# Fails when two migration files share the same numeric prefix, EXCEPT for the
# historically-applied collisions listed in ALLOWLIST below. Those legacy pairs
# (063/074/122) are already applied in production and cannot be renamed without
# desyncing the Supabase migration ledger (see 066/067 rename precedent and
# 082_migration_ledger_backfill.sql). New collisions must still be fixed by
# renaming to the next free prefix.
#
# This is a GLOBAL check (all prefixes), unlike the touched-only PR check that
# previously lived in .github/workflows/migration-guard.yml.
set -e

# Legacy collisions that predate the collision guard and are immutable in prod.
ALLOWLIST="063 074 122"

dups=$(ls infra/supabase/migrations/*.sql 2>/dev/null \
  | sed 's|.*/\([0-9]*\)_.*|\1|' \
  | sort | uniq -d)

unexpected=""
for d in $dups; do
  case " $ALLOWLIST " in
    *" $d "*) ;;                       # allowlisted legacy collision — ignore
    *) unexpected="$unexpected $d" ;;  # new collision — fail
  esac
done

unexpected=$(echo "$unexpected" | tr ' ' '\n' | grep -v '^$' || true)

if [ -n "$unexpected" ]; then
  echo "ERROR: NEW duplicate migration prefixes detected:"
  echo "$unexpected"
  echo ""
  echo "Rename one of the conflicting files to the next available prefix."
  echo "(Allowlisted legacy collisions: $ALLOWLIST)"
  exit 1
fi

echo "OK: no new migration prefix collisions (allowlisted legacy: $ALLOWLIST)"
