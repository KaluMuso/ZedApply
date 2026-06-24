-- F9: employer-portal job listings (pay-per-post).
-- Scraped/admin jobs keep employer_id NULL. Employer posts set employer_id
-- and stay inactive until listing_paid_at is set by Lenco verify.

ALTER TABLE jobs
  ADD COLUMN IF NOT EXISTS employer_id UUID REFERENCES employers(id) ON DELETE SET NULL;

ALTER TABLE jobs
  ADD COLUMN IF NOT EXISTS listing_paid_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_jobs_employer_id
  ON jobs (employer_id)
  WHERE employer_id IS NOT NULL;

COMMENT ON COLUMN jobs.employer_id IS
  'Employer portal account that posted this listing (source=partner). NULL for scraper/admin jobs.';

COMMENT ON COLUMN jobs.listing_paid_at IS
  'When the employer paid the K500 listing fee. NULL = draft awaiting payment.';
