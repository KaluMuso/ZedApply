-- renamed from 122_admin_scraper_upgrades.sql on 2026-07-02 per MIGRATION_LEDGER_AUDIT.md
-- Migration: 165_admin_scraper_upgrades.sql
-- Description: Adds target_type to scrape_targets to support tenders.
-- Idempotent: safe when column/constraint already exist (applied OOB in prod).

BEGIN;

ALTER TABLE public.scrape_targets
  ADD COLUMN IF NOT EXISTS target_type TEXT NOT NULL DEFAULT 'jobs';

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conrelid = 'public.scrape_targets'::regclass
      AND conname = 'scrape_targets_target_type_check'
  ) THEN
    ALTER TABLE public.scrape_targets
      ADD CONSTRAINT scrape_targets_target_type_check
      CHECK (target_type IN ('jobs', 'tenders'));
  END IF;
END $$;

COMMIT;
