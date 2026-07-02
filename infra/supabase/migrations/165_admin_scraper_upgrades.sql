-- renamed from 122_admin_scraper_upgrades.sql on 2026-07-02 per MIGRATION_LEDGER_AUDIT.md
-- Migration: 122_admin_scraper_upgrades.sql
-- Description: Adds target_type to scrape_targets to support tenders.

ALTER TABLE public.scrape_targets 
ADD COLUMN target_type TEXT NOT NULL DEFAULT 'jobs' CHECK (target_type IN ('jobs', 'tenders'));
