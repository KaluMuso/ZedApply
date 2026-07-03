-- 169_dedupe_key_generated_canonical.sql
--
-- PURPOSE (SCHEMA_DRIFT_AUDIT_2026_07_03.md §5.1 — drift resolution)
-- ------------------------------------------------------------------
-- Adopt production's GENERATED ALWAYS design for jobs.dedupe_key as canonical,
-- superseding the trigger-maintained design declared by 107 + 140.
--
-- Production reality (catalog-verified 2026-07-03):
--   * dedupe_key is GENERATED ALWAYS ... STORED with a TRIMmed formula:
--       lower(btrim(title)) || '|' || lower(btrim(coalesce(company,'')))
--                           || '|' || lower(btrim(coalesce(location,'')))
--   * fn_jobs_set_dedupe_key and trg_jobs_dedupe_key (migration 107) were
--     NEVER applied to prod (140's ledger row is record-only — phantom pattern).
--   * 3 of 1037 rows carry leading/trailing whitespace in title/company/location,
--     so the TRIM in the generation expression is load-bearing: converting to the
--     un-trimmed 107 formula would change those keys.
--
-- DECISION
-- --------
-- Keep the generated column. It recomputes on UPDATE, which means an admin edit
-- (PATCH /api/v1/admin/jobs/{job_id}) that lands on another active job's
-- (title, company, location) triple raises a UniqueViolation on
-- idx_jobs_dedupe_key_active. That collision is handled at the API layer:
-- apps/backend/app/api/v1/admin.py catches it and returns an actionable 409
-- (contract pinned by tests/test_admin_jobs_update.py). This is preferred over
-- 107's INSERT-only trigger, which leaves dedupe_key stale after edits and lets
-- true duplicates slip past ingest dedup.
--
-- EFFECT BY ENVIRONMENT
-- ---------------------
-- * Production: trigger/function drops are no-ops (they don't exist); the DO
--   block sees attgenerated = 's' and does nothing; index already exists.
--   Only the COMMENT changes. Zero DDL against live data.
-- * Fresh build: 107 created the trigger+function and 140 the plain TEXT column;
--   this migration drops all three and rebuilds dedupe_key as GENERATED ALWAYS,
--   then recreates the partial unique index (dropped with the column).
--
-- ROLLBACK: revert to the 107/140 design — drop the generated column, re-add
-- plain TEXT, backfill with the expression above, recreate the index, recreate
-- fn_jobs_set_dedupe_key + trg_jobs_dedupe_key per 107.
--
-- APPLIES AFTER: 168_reconcile_ledger_pass2.sql

BEGIN;

-- ── 1. Retire the 107 trigger design (fresh builds only; no-op on prod) ─────

DROP TRIGGER IF EXISTS trg_jobs_dedupe_key ON public.jobs;
DROP FUNCTION IF EXISTS public.fn_jobs_set_dedupe_key();

-- ── 2. Ensure dedupe_key is GENERATED ALWAYS ... STORED ────────────────────

DO $$
DECLARE
    gen "char";
BEGIN
    SELECT a.attgenerated INTO gen
    FROM pg_attribute a
    WHERE a.attrelid = 'public.jobs'::regclass
      AND a.attname = 'dedupe_key'
      AND NOT a.attisdropped;

    IF NOT FOUND OR gen <> 's' THEN
        -- Plain column from 140 (or missing): replace with the generated
        -- column. DROP COLUMN also drops idx_jobs_dedupe_key_active; it is
        -- recreated in step 3.
        ALTER TABLE public.jobs DROP COLUMN IF EXISTS dedupe_key;
        ALTER TABLE public.jobs ADD COLUMN dedupe_key text GENERATED ALWAYS AS (
            lower(trim(both from title))
            || '|' || lower(trim(both from coalesce(company, '')))
            || '|' || lower(trim(both from coalesce(location, '')))
        ) STORED;
    END IF;
END $$;

-- ── 3. Partial unique index: ingest-time dedup on active listings only ─────

CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_dedupe_key_active
    ON public.jobs (dedupe_key)
    WHERE is_active = true;

COMMENT ON COLUMN public.jobs.dedupe_key IS
    'Ingest dedup key: lower(btrim(title))|lower(btrim(company))|lower(btrim(location)). '
    'GENERATED ALWAYS STORED (migration 169, canonicalising prod) — recomputes on '
    'UPDATE, so admin edits colliding with idx_jobs_dedupe_key_active get a 409 '
    'from the API layer (admin.py). Supersedes the 107/140 trigger design.';

COMMIT;
