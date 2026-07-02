# Supabase migrations

SQL migrations for Zed CV live in this directory. See `MIGRATION_LEDGER_AUDIT.md` at the repo root for the 2026-07-02 ledger audit and reconciliation history.

## Adding a migration

1. Find the highest numeric prefix in this folder (currently **165** after PR U renames).
2. Create `NNN_descriptive_name.sql` with **NNN strictly greater** than that max.
3. Wrap DDL in `BEGIN;` / `COMMIT;` when the migration has multiple statements.
4. Prefer idempotent forms: `CREATE TABLE IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`, `CREATE OR REPLACE`, `CREATE INDEX IF NOT EXISTS`.
5. Never edit a migration that has already been applied to production — add a follow-up migration instead.
6. Update `docs/openapi.yaml` only when the migration exposes new API-facing schema (rare).

## Applying to production

- Do **not** run `supabase db push` against prod until the ledger matches the live schema (see audit §7).
- Record-only ledger fixes go in dedicated `*_reconcile_ledger.sql` files; operators run them manually in the Supabase SQL Editor.
- After reconciliation, apply new migrations in order and record each row in `supabase_migrations.schema_migrations`.

## Prefix collisions

Each `NNN_` prefix must map to **one** file. If two migrations share a prefix, rename the non-canonical file to the next free number and document the decision in a comment-only migration (see `162_rename_collisions.sql`).

## Further reading

- `MIGRATION_LEDGER_AUDIT.md` — live ledger snapshot, drift analysis, P0/P1/P2 plan
- `ROLLBACK_NOTES.md` — inverse operations for remediation migrations
- `AGENTS.md` §2 — invariants (embedding dim, matching weights, immutable migrations)
