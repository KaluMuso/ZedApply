-- 176: persist the rendered branded social-card URL on the job row.
--
-- publish_job_to_channels renders a 1080x1080 branded card and uploads it
-- to the public `social-cards` bucket (migration 174). Storing the public
-- URL on the job lets the frontend serve the SAME card as the og:image on
-- /jobs/{id}, so WhatsApp/Facebook link previews show the branded design
-- instead of the generic OG fallback — no re-render per crawler hit.
--
-- Plain nullable text, no backfill: rows get populated lazily the next
-- time a card is rendered for them (publisher or on-demand helper).

BEGIN;

ALTER TABLE jobs ADD COLUMN IF NOT EXISTS social_card_url text;

COMMENT ON COLUMN jobs.social_card_url IS
  'Public social-cards bucket URL of the last rendered branded job card (og:image + channel posts).';

COMMIT;
