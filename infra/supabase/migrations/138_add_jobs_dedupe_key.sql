-- 138_add_jobs_dedupe_key.sql
--
-- PURPOSE (audit AUDIT_2026_06_24.md, finding C2 — reproducibility drift)
-- ----------------------------------------------------------------------
-- 107_dedupe_key_trigger_insert_only.sql maintains jobs.dedupe_key and relies
-- on the partial unique index idx_jobs_dedupe_key_active, but NEITHER the column
-- NOR the index is created by any tracked migration. They exist only in
-- production (manual drift), so a fresh `supabase db push` cannot reproduce the
-- ingest-dedup schema.
--
-- This migration adds both, idempotently:
--   * On production: ADD COLUMN IF NOT EXISTS / CREATE INDEX IF NOT EXISTS are
--     no-ops; the backfill UPDATE touches nothing (all rows already keyed).
--   * On a fresh build: the column/index are created; there are no rows to
--     backfill.
--
-- The dedupe_key formula mirrors fn_jobs_set_dedupe_key() in 107 exactly:
--   lower(title || '|' || coalesce(company,'') || '|' || coalesce(location,''))
--
-- ORDERING: 107 (trigger) sorts before 138. plpgsql trigger bodies are not
-- validated against the column until an INSERT runs; on a fresh apply no INSERTs
-- occur between 107 and 138, so the column exists before any real ingest.
--
-- NOTE on duplicates: the unique index is partial on is_active. Production
-- active jobs are already unique by dedupe_key (the index has been enforcing
-- this), and a fresh build has no rows, so index creation cannot fail in either
-- real scenario. An environment seeded with duplicate ACTIVE jobs sharing the
-- same (title, company, location) must dedup before applying.
--
-- ROLLBACK: DROP INDEX IF EXISTS idx_jobs_dedupe_key_active; ALTER TABLE
-- public.jobs DROP COLUMN IF EXISTS dedupe_key;  (see ROLLBACK_NOTES.md)

BEGIN;

ALTER TABLE public.jobs
    ADD COLUMN IF NOT EXISTS dedupe_key TEXT;

-- Backfill only rows missing a key (no-op on production).
UPDATE public.jobs
SET dedupe_key = lower(
        title
        || '|' || coalesce(company, '')
        || '|' || coalesce(location, '')
    )
WHERE dedupe_key IS NULL;

-- Partial unique index: enforces ingest-time dedup on active listings only.
CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_dedupe_key_active
    ON public.jobs (dedupe_key)
    WHERE is_active = true;

COMMENT ON COLUMN public.jobs.dedupe_key IS
    'Ingest dedup key: lower(title|company|location). Set INSERT-only by '
    'fn_jobs_set_dedupe_key (migration 107). Enforced by '
    'idx_jobs_dedupe_key_active on active rows.';

COMMIT;
