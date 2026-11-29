-- 195: allow jobs.apply_source = 'listing_page'.
--
-- LinkedIn ("Easy Apply") and GoZambiaJobs ("Apply for this job" ->
-- /jobs/<id>/apply) jobs often have no employer URL/email: applying happens on
-- the listing page itself. After enrichment finds nothing better, the
-- canonical listing URL is stored as apply_url with apply_source='listing_page'
-- (app/services/listing_page_apply.py) instead of the job failing review with
-- no_apply_path. Widens the CHECK from migration 190.
ALTER TABLE public.jobs DROP CONSTRAINT IF EXISTS jobs_apply_source_check;
ALTER TABLE public.jobs
    ADD CONSTRAINT jobs_apply_source_check
    CHECK (apply_source IS NULL OR apply_source IN (
        'direct', 'source_fallback', 'enriched', 'description_email',
        'description_url', 'listing_page'
    )) NOT VALID;
ALTER TABLE public.jobs VALIDATE CONSTRAINT jobs_apply_source_check;
