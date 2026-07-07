-- 179: allow the daily 'salary_spotlight' publish kind.
--
-- salary_spotlight is the once-per-day salary-led social card post
-- (app/services/salary_spotlight.py, fired from the deadline-reminders
-- cron). Without this the publish_kind CHECK from migration 175 rejects
-- the channel_publish_log row, which silently breaks dedup and would
-- re-post the same spotlight every cron tick (same failure mode as the
-- July 5-6 repost storm 175 fixed).
--
-- Pattern copied from 175: drop + re-add the constraint with the full
-- allowlist. Do NOT edit 175 — extend here.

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
      'weekly_roundup'::text,
      'salary_spotlight'::text
    ])
    OR publish_kind ~ '^deadline_[0-9]+d$'
  );
