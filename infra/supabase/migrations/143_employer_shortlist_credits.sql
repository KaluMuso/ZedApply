-- F9b: pay-per-qualified-shortlist — K2,500 pack of 20 CV unlock credits.
-- Credits are debited when an employer unlocks a matched candidate for a job.

CREATE TABLE IF NOT EXISTS employer_shortlist_wallets (
  employer_id UUID PRIMARY KEY REFERENCES employers(id) ON DELETE CASCADE,
  credits_balance INTEGER NOT NULL DEFAULT 0 CHECK (credits_balance >= 0),
  credits_purchased_total INTEGER NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS employer_shortlist_unlocks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  employer_id UUID NOT NULL REFERENCES employers(id) ON DELETE CASCADE,
  job_id UUID NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  candidate_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  match_id UUID REFERENCES matches(id) ON DELETE SET NULL,
  unlocked_by_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  match_score REAL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (employer_id, job_id, candidate_user_id)
);

CREATE INDEX IF NOT EXISTS idx_shortlist_unlocks_job
  ON employer_shortlist_unlocks (job_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_shortlist_unlocks_employer
  ON employer_shortlist_unlocks (employer_id, created_at DESC);

COMMENT ON TABLE employer_shortlist_wallets IS
  'Prepaid shortlist credits for employer job postings (K2,500 = 20 unlocks).';

COMMENT ON TABLE employer_shortlist_unlocks IS
  'Qualified candidate CV unlocks per employer job; one credit per unique candidate.';
