-- 141_guard_expired_jobs_cron.sql
--
-- PURPOSE (audit AUDIT_2026_06_24.md, finding H8)
-- ----------------------------------------------
-- 067_job_expiration_cron.sql schedules deactivate_expired_jobs() via
-- cron.schedule() with no guard. This migration (re)schedules the same job
-- defensively, wrapped in a pg_cron presence check, so the statement is a safe
-- no-op on environments where the cron schema is unavailable.
--
-- IDEMPOTENT: cron.schedule() upserts by job name, so re-running this only
-- refreshes the existing 'zedcv-deactivate-expired-jobs' entry. The schedule
-- (30 2 * * * = 02:30 UTC / 04:30 CAT) and target are identical to 067.
--
-- SCOPE NOTE: 067 itself runs `CREATE EXTENSION IF NOT EXISTS pg_cron`
-- unconditionally and sorts before this file, so on a non-Supabase Postgres
-- that cannot create the extension, 067 still aborts before reaching 139. On
-- Supabase (prod + staging branch) pg_cron is always available, so this guard
-- protects the re-schedule statement and documents the intended robustness.
-- Fully decoupling 067 from pg_cron would require editing 067 (immutable).
--
-- ROLLBACK: none required (idempotent reschedule). To remove:
--   SELECT cron.unschedule('zedcv-deactivate-expired-jobs');  (see ROLLBACK_NOTES.md)

BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
        PERFORM cron.schedule(
            'zedcv-deactivate-expired-jobs',
            '30 2 * * *',
            $cron$SELECT public.deactivate_expired_jobs();$cron$
        );
        RAISE NOTICE '139: zedcv-deactivate-expired-jobs (re)scheduled at 30 2 * * * UTC';
    ELSE
        RAISE NOTICE '139: pg_cron not installed; skipping deactivate-expired-jobs schedule';
    END IF;
END;
$$;

COMMIT;
