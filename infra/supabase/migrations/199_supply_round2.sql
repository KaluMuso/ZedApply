-- 199: supply round 2.
--
-- 1. deactivate_expired_jobs(): daily auto-hide of expired jobs, now on the
--    Lusaka calendar date and recording WHY (deactivation_reason='expired',
--    closure_reason, closed_at). Nothing is deleted; rows just go inactive and
--    leave the review queue. pg_cron job 'zedcv-deactivate-expired-jobs'
--    (migrations 067/141) keeps calling this function; it is rescheduled to
--    23:30 UTC = 01:30 Africa/Lusaka (CAT = UTC+2, no DST).
-- 2. jobs.scrape_target_id: which scrape_target produced a job, so the admin
--    Scrape Targets tab can show per-target yield (found / published).
-- 3. scrape_targets: run-level counters (last_items_found, last_new_inserted,
--    consecutive_empty_runs) so "ok but found nothing" is distinguishable from
--    a healthy target (MCAZ / REA reported last_status=ok with 0 items).
--
-- Idempotent. Never edits earlier migrations.

BEGIN;

-- 1. Expired-job sweep -------------------------------------------------------
CREATE OR REPLACE FUNCTION public.deactivate_expired_jobs()
RETURNS INTEGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_count INTEGER;
    v_today DATE := (NOW() AT TIME ZONE 'Africa/Lusaka')::date;
BEGIN
    UPDATE public.jobs
    SET is_active = false,
        is_review_required = false,
        review_reason = 'auto_dismissed_expired',
        admin_review_reason = NULL,
        deactivation_reason = 'expired',
        closure_reason = COALESCE(closure_reason, 'Closing date passed'),
        closed_at = COALESCE(closed_at, NOW()),
        updated_at = NOW()
    WHERE is_active = true
      AND closing_date IS NOT NULL
      AND closing_date < v_today;

    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$;

COMMENT ON FUNCTION public.deactivate_expired_jobs() IS
    'Hides (is_active=false, deactivation_reason=expired) jobs whose '
    'closing_date is before today in Africa/Lusaka. Never deletes. Returns the '
    'number of rows updated. Scheduled daily 23:30 UTC (01:30 Lusaka) via pg_cron.';

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
        PERFORM cron.schedule(
            'zedcv-deactivate-expired-jobs',
            '30 23 * * *',
            $cron$SELECT public.deactivate_expired_jobs();$cron$
        );
    ELSE
        RAISE NOTICE '199: pg_cron not installed; call POST /admin/jobs/bulk-deactivate-expired daily instead';
    END IF;
END;
$$;

-- 2. Job -> scrape target link ------------------------------------------------
ALTER TABLE public.jobs
    ADD COLUMN IF NOT EXISTS scrape_target_id UUID
        REFERENCES public.scrape_targets(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_scrape_target_id
    ON public.jobs (scrape_target_id, created_at DESC)
    WHERE scrape_target_id IS NOT NULL;

COMMENT ON COLUMN public.jobs.scrape_target_id IS
    'scrape_targets row that discovered this job (NULL for board/n8n/manual jobs).';

-- Conservative backfill for rows the target scraper inserted before this
-- column existed: same company name AND same host as the target URL.
UPDATE public.jobs j
SET scrape_target_id = t.id
FROM public.scrape_targets t
WHERE j.scrape_target_id IS NULL
  AND COALESCE(t.target_type, 'jobs') = 'jobs'
  AND lower(j.company) = lower(t.company_name)
  AND substring(j.source_url FROM '^https?://([^/]+)') =
      substring(t.url FROM '^https?://([^/]+)');

-- 3. Run-level counters --------------------------------------------------------
ALTER TABLE public.scrape_targets
    ADD COLUMN IF NOT EXISTS last_items_found INTEGER,
    ADD COLUMN IF NOT EXISTS last_new_inserted INTEGER,
    ADD COLUMN IF NOT EXISTS consecutive_empty_runs INTEGER NOT NULL DEFAULT 0;

COMMIT;
