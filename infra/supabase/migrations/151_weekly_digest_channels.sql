-- 142: Weekly digest dedup channels for user_notifications

BEGIN;

ALTER TABLE user_notifications
  DROP CONSTRAINT IF EXISTS user_notifications_channel_check;

ALTER TABLE user_notifications
  ADD CONSTRAINT user_notifications_channel_check
  CHECK (channel IN (
    'whatsapp_daily_digest',
    'whatsapp_manual',
    'email_digest',
    'whatsapp_auto_match',
    'email_auto_match',
    'email_weekly_digest',
    'whatsapp_weekly_digest'
  ));

COMMIT;
