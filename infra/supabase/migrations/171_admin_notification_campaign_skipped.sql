-- 171: Track skipped recipients (no push subscription) separately from failures
-- so admin broadcast results show why users were not reached.
-- Depends on 101_admin_broadcast_notifications.

BEGIN;

ALTER TABLE admin_notification_campaigns
    ADD COLUMN IF NOT EXISTS recipients_skipped INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN admin_notification_campaigns.recipients_skipped IS
    'Recipients skipped at delivery time (e.g. no active web push subscription).';

COMMIT;
