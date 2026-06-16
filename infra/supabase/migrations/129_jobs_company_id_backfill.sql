-- Migration: 129_jobs_company_id_backfill.sql
-- Description: Backfill jobs.company_id from jobs.company text and auto-link
--              on future inserts/updates via a BEFORE trigger.
--
-- Context: PR Y1a (migration 127) created public.companies and added
-- jobs.company_id UUID REFERENCES companies(id) ON DELETE SET NULL. PR Y1b/Y1c/Y1d
-- shipped ingest, browse, and clickable company-name UX, but JobCard still
-- derives the /companies/[slug] URL client-side from the free-text jobs.company
-- field. This migration backfills the FK column where a canonical employer
-- already exists in the directory, and installs an idempotent trigger so we
-- never have to run a manual backfill again — once a company row exists,
-- future job ingests link to it automatically.
--
-- Design notes:
--   * Normalisation strips Ltd/Limited/Plc/Pty Ltd/Inc/Corp/LLC and the
--     "(Zambia)" / "(Z)" suffixes that scrapers sometimes preserve. Collapses
--     whitespace. Case-insensitive. IMMUTABLE so it can be indexed if we ever
--     need to.
--   * Trigger does NOT auto-create stub company rows on miss. That keeps the
--     /companies browse curated. Stub-creation is a deliberate product
--     decision that lands in a later PR if we choose.
--   * Backfill is a single UPDATE — safe on the current 693-row jobs table.
--     If the table grows past ~1M, switch to a chunked UPDATE … WHERE id IN
--     (SELECT … LIMIT 10000) loop.

BEGIN;

-- ── 1. Normalisation helper ─────────────────────────────────────────────
-- Strips common corporate suffixes from an employer name so scraper-text
-- variants ("Zanaco PLC", "Zanaco Plc", "Zanaco ") all collapse to the same
-- canonical key as the curated row ("Zanaco").
CREATE OR REPLACE FUNCTION public.normalize_company_name(name TEXT)
RETURNS TEXT
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
AS $$
  SELECT TRIM(BOTH FROM
    REGEXP_REPLACE(
      REGEXP_REPLACE(LOWER(TRIM(COALESCE(name, ''))), '\s+', ' ', 'g'),
      '\s+(ltd|limited|plc|pty ltd|inc|corp|corporation|llc|\(zambia\) ltd|\(z\) ltd|\(zambia\)|zambia ltd)$',
      ''
    )
  );
$$;

COMMENT ON FUNCTION public.normalize_company_name IS
  'Canonicalises an employer name for FK linking — lowercase, whitespace-collapsed, common corporate suffixes stripped.';

-- ── 2. One-shot backfill ────────────────────────────────────────────────
-- Only touches rows where company_id is NULL — re-running the migration is a
-- no-op on already-linked rows. Uses DISTINCT ON to pick a deterministic
-- company in the unlikely case two curated companies normalise to the same
-- key (we'd rather pick the alphabetically-first match than skip the row).
UPDATE public.jobs j
SET company_id = match.id
FROM (
  SELECT DISTINCT ON (public.normalize_company_name(c.name))
    public.normalize_company_name(c.name) AS norm_key,
    c.id
  FROM public.companies c
  WHERE c.is_active = TRUE
  ORDER BY public.normalize_company_name(c.name), c.name
) AS match
WHERE j.company_id IS NULL
  AND j.company IS NOT NULL
  AND j.company != ''
  AND public.normalize_company_name(j.company) = match.norm_key;

-- ── 3. Auto-link trigger ────────────────────────────────────────────────
-- Fires BEFORE INSERT OR UPDATE OF company so the FK is populated in the
-- same row touch (no second UPDATE round-trip). Only acts when company_id
-- is NULL — preserves any admin-set override.
CREATE OR REPLACE FUNCTION public.jobs_auto_link_company()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
  resolved_id UUID;
BEGIN
  -- Skip if FK already set OR no company text to match against
  IF NEW.company_id IS NOT NULL THEN
    RETURN NEW;
  END IF;
  IF NEW.company IS NULL OR NEW.company = '' THEN
    RETURN NEW;
  END IF;

  SELECT c.id
    INTO resolved_id
  FROM public.companies c
  WHERE c.is_active = TRUE
    AND public.normalize_company_name(c.name) = public.normalize_company_name(NEW.company)
  ORDER BY c.name
  LIMIT 1;

  IF resolved_id IS NOT NULL THEN
    NEW.company_id := resolved_id;
  END IF;

  RETURN NEW;
END;
$$;

COMMENT ON FUNCTION public.jobs_auto_link_company IS
  'Auto-attaches jobs.company_id by matching jobs.company text against companies.name (normalized).';

-- Drop+recreate so re-running the migration is idempotent
DROP TRIGGER IF EXISTS jobs_auto_link_company_trigger ON public.jobs;
CREATE TRIGGER jobs_auto_link_company_trigger
  BEFORE INSERT OR UPDATE OF company ON public.jobs
  FOR EACH ROW
  EXECUTE FUNCTION public.jobs_auto_link_company();

COMMIT;

-- ── Verification (run after applying) ───────────────────────────────────
-- SELECT
--   (SELECT COUNT(*) FROM public.jobs WHERE company_id IS NOT NULL) AS linked,
--   (SELECT COUNT(*) FROM public.jobs WHERE company IS NOT NULL AND company_id IS NULL) AS unlinked_with_text;
--
-- Expected after this migration: linked ≈ 11 (the rows where company text
-- matched a curated entry in the 147-row directory). Add more Career CSVs
-- via PR Y1b's ingest endpoint and the trigger will link new jobs as they
-- arrive.
