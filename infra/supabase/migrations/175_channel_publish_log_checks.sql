-- 175: channel_publish_log CHECK constraints were rejecting every write from
-- the current publishers, which silently broke publish dedup and caused the
-- July 5-6 repost storm (every 5-min cron re-posted the same jobs because no
-- log row could ever be recorded):
--   * channel check lacked 'facebook_page' and 'instagram' (Meta Graph, #439)
--   * publish_kind check lacked 'weekly_roundup' (#442) and the configurable
--     'deadline_{N}d' kinds (#439 replaced the fixed 'deadline_alert')
-- _log_publish swallows write errors by design (logging must never break a
-- send), so the violations only showed up as missing dedup rows.

ALTER TABLE channel_publish_log
  DROP CONSTRAINT IF EXISTS channel_publish_log_channel_check;
ALTER TABLE channel_publish_log
  ADD CONSTRAINT channel_publish_log_channel_check CHECK (
    channel = ANY (ARRAY[
      'whatsapp_channel'::text,
      'facebook_group'::text,
      'facebook_page'::text,
      'instagram'::text,
      'telegram_backup'::text,
      'behavioral_hook'::text
    ])
  );

ALTER TABLE channel_publish_log
  DROP CONSTRAINT IF EXISTS channel_publish_log_publish_kind_check;
ALTER TABLE channel_publish_log
  ADD CONSTRAINT channel_publish_log_publish_kind_check CHECK (
    publish_kind = ANY (ARRAY[
      'new_job'::text,
      'trending'::text,
      'deadline_alert'::text,
      'high_salary'::text,
      'graduate'::text,
      'behavioral'::text,
      'weekly_growth'::text,
      'retention'::text,
      'referral'::text,
      'content_factory'::text,
      'weekly_roundup'::text
    ])
    OR publish_kind ~ '^deadline_[0-9]+d$'
  );
