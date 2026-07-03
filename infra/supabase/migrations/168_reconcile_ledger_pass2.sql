-- 168_reconcile_ledger_pass2.sql
--
-- Record-only ledger reconciliation, pass 2 (schema drift audit 2026-07-03).
--
-- UNLIKE 161 (which inserted rows for migrations later found NOT to have run,
-- causing the 8-day matching outage), every row below was inserted ONLY AFTER
-- direct catalog verification against production on 2026-07-03: each object
-- the file declares was confirmed live via to_regclass / pg_proc / cron.job /
-- pg_constraint (see SCHEMA_DRIFT_AUDIT_2026_07_03.md for the evidence table).
--
--   141: cron.job 'zedcv-deactivate-expired-jobs' exists, active, 30 2 * * *
--   146: public.credit_matches_for_cycle(uuid,uuid[],int,tstz,tstz) exists
--   148: cron.job 'zedcv-downgrade-expired-subscriptions' exists, active
--   151: user_notifications_channel_check constraint matches the 7-channel
--        list verbatim (also covered by the 2026-07-02 repair row
--        20260702210558, recorded here under its canonical filename)
--   161/162: the reconciliation/comment files themselves (161's rows are in
--        the ledger, so it ran; 162 is comments-only)
--   163: trusted_devices + users.otp_channel_preference live (originally
--        recorded as 063_trusted_devices_and_sensitive_actions, version
--        20260702120031; row added under post-rename filename so a future
--        `supabase db push` NEVER re-runs 163's unconditional
--        `UPDATE users SET otp_channel_preference='whatsapp'`)
--   164: billing_email_log + index live (never recorded under 074 or 164)
--
-- Versions 20260702120068/69 fill the gap 161 left between 159 (...067) and
-- 165 (...070); the 2026-07-03 rows use today's timestamp.
--
-- Idempotent: ON CONFLICT (version) DO NOTHING.

BEGIN;

INSERT INTO supabase_migrations.schema_migrations (version, name)
VALUES
    ('20260702120068', '163_trusted_devices_and_sensitive_actions'),
    ('20260702120069', '164_billing_email_log'),
    ('20260703090001', '141_guard_expired_jobs_cron'),
    ('20260703090002', '146_credit_matches_atomic'),
    ('20260703090003', '148_downgrade_subs_pgcron'),
    ('20260703090004', '151_weekly_digest_channels'),
    ('20260703090005', '161_reconcile_ledger'),
    ('20260703090006', '162_rename_collisions')
ON CONFLICT (version) DO NOTHING;

COMMIT;
