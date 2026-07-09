-- 187: sponsored notification fields on admin_notification_campaigns.
--
-- v1 keeps advertiser details on the campaign (admin-composed; no advertiser
-- accounts yet, per the design doc). A sponsored campaign carries the paying
-- advertiser name/logo, an EXTERNAL click_url (distinct from the internal
-- deep-link url), an optional skills target that ANDs with the audience, and a
-- click counter for billing/reporting.
ALTER TABLE public.admin_notification_campaigns
  ADD COLUMN IF NOT EXISTS is_sponsored boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS advertiser_name text,
  ADD COLUMN IF NOT EXISTS advertiser_logo_url text,
  ADD COLUMN IF NOT EXISTS click_url text,
  ADD COLUMN IF NOT EXISTS target_skills text[],
  ADD COLUMN IF NOT EXISTS clicks integer NOT NULL DEFAULT 0;
