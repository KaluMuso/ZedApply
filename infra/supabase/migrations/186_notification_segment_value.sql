-- 186: notification campaign segmentation value.
--
-- Broadcasts can now target a segment beyond all/tier: a location (matched
-- against users.location), activity band (active/dormant via last_active_at),
-- or alert frequency. segment_value carries the chosen value for those audiences.
ALTER TABLE public.admin_notification_campaigns ADD COLUMN IF NOT EXISTS segment_value text;
