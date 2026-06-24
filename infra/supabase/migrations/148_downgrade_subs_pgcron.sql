-- 148_downgrade_subs_pgcron.sql
--
-- PURPOSE (audit R3/H9 / Stage 5): pg_cron fallback for downgrade_expired_subscriptions
-- when n8n subscription_expiry_daily is disabled or delayed.

BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
        PERFORM cron.schedule(
            'zedcv-downgrade-expired-subscriptions',
            '0 3 * * *',
            $cron$SELECT public.downgrade_expired_subscriptions();$cron$
        );
        RAISE NOTICE '145: zedcv-downgrade-expired-subscriptions scheduled at 0 3 * * * UTC';
    ELSE
        RAISE NOTICE '145: pg_cron not installed; skipping downgrade-expired-subscriptions schedule';
    END IF;
END;
$$;

COMMIT;
