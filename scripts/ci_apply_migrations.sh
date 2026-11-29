#!/usr/bin/env bash
# Apply every infra/supabase/migrations/*.sql, in filename order, to a
# disposable Postgres, then run the smoke query. Fails on the FIRST error and
# names the migration file. Used by .github/workflows/migration-guard.yml and
# runnable locally (see docs/MIGRATIONS_CI.md).
#
# Connection: standard libpq env vars (PGHOST, PGPORT, PGUSER, PGPASSWORD,
# PGDATABASE). DANGER: this creates roles/schemas and runs arbitrary DDL; only
# point it at a throwaway database.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MIG_DIR="$ROOT/infra/supabase/migrations"
CI_DIR="$ROOT/infra/supabase/ci"

psql_run() { psql -X -q -v ON_ERROR_STOP=1 "$@"; }

echo "::group::bootstrap"
psql_run -f "$CI_DIR/bootstrap.sql"
echo "::endgroup::"

# Optional: install the pg_cron stub (needs the extension dir path, passed by CI
# after copying the stub files into the server). If the extension is not
# available the migrations that need it will fail loudly, by design.
if [ "${SKIP_PG_CRON_CHECK:-0}" != "1" ]; then
  psql_run -tAc "SELECT count(*) FROM pg_available_extensions WHERE name IN ('vector','pg_cron')" \
    | grep -qx 2 || { echo "ERROR: 'vector' and 'pg_cron' (stub) must be available" >&2; exit 1; }
fi

KNOWN="$CI_DIR/known_legacy_failures.txt"
known_failure() {  # is $1 listed in the frozen legacy-failure list?
  grep -v '^#' "$KNOWN" | cut -d'|' -f1 | tr -d ' ' | grep -qx "$1"
}

count=0
tolerated=0
# C-locale sort == plain filename order (001_... < 010_... < 100_...).
while IFS= read -r f; do
  name="$(basename "$f")"
  if out="$(psql_run -f "$f" 2>&1)"; then
    count=$((count + 1))
    if known_failure "$name"; then
      echo "::notice::$name is in known_legacy_failures.txt but now applies cleanly; remove it from the list"
    fi
  elif known_failure "$name"; then
    tolerated=$((tolerated + 1))
    echo "::warning::tolerated known legacy failure: $name"
  else
    echo "::error file=infra/supabase/migrations/$name::Migration $name failed"
    echo "FAILED migration: $name"
    echo "$out" | tail -n 25
    exit 1
  fi
done < <(LC_ALL=C find "$MIG_DIR" -maxdepth 1 -name '*.sql' | LC_ALL=C sort)

echo "$tolerated known legacy migration(s) tolerated (see known_legacy_failures.txt)."
echo "Applied $count migrations cleanly."

echo "::group::smoke test"
psql_run -f "$CI_DIR/smoke.sql" 2>&1
echo "::endgroup::"
echo "OK"
