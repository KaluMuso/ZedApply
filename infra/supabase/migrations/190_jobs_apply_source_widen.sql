-- 190: widen jobs.apply_source CHECK.
--
-- Migration 039 allowed only ('direct','source_fallback','enriched'), but
-- description_body_extractor / deep_link_jobs legitimately write
-- 'description_email' and 'description_url' (the frontend applyLink.ts already
-- understands both). Every such UPDATE failed with
-- `violates check constraint "jobs_apply_source_check"` (Sentry ZEDCV-BACKEND-5P/5Q)
-- which aborted deep-enrich-tick patches.
ALTER TABLE public.jobs DROP CONSTRAINT IF EXISTS jobs_apply_source_check;
ALTER TABLE public.jobs
    ADD CONSTRAINT jobs_apply_source_check
    CHECK (apply_source IS NULL OR apply_source IN (
        'direct', 'source_fallback', 'enriched', 'description_email', 'description_url'
    )) NOT VALID;
ALTER TABLE public.jobs VALIDATE CONSTRAINT jobs_apply_source_check;
