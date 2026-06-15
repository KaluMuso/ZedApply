-- Migration: 125_tender_tier_config.sql
-- Description: Tender-specific tier_config table + canonical seed rows.
-- Roadmap: docs/ROADMAP_2026_Q3.md §1
-- PR N2 — schema only. Code wiring (richer gating in /tenders/{id}) lands
-- in a follow-up PR; for now tenders.py keeps using subscription_tier != 'free'
-- as the gate.

-- ── Why a separate table from public.tier_config ─────────────────────────
-- public.tier_config carries matches-specific columns (matches_limit) and
-- the tier values map to the JOB matching product (free, starter, professional,
-- super_standard). Tenders need their own naming (Watcher/Pro/Plus/Elite),
-- their own prices, and their own capability flags (contact visibility, docs,
-- evaluation criteria). Folding both into one table would either force a
-- product column everywhere or smear capability flags across unrelated rows.
-- Separate table is the simpler split.

BEGIN;

CREATE TABLE IF NOT EXISTS public.tender_tier_config (
  tier TEXT PRIMARY KEY,
  display_name TEXT NOT NULL,
  price_ngwee BIGINT NOT NULL,                 -- 0 for free; e.g. 50000 = K500
  billing_period_days INTEGER NOT NULL DEFAULT 30,
  sort_order INTEGER NOT NULL DEFAULT 0,
  marketing_blurb TEXT,
  is_highlighted BOOLEAN NOT NULL DEFAULT FALSE,

  -- Capability flags. The tenders.py detail endpoint will read these to
  -- decide what to redact for the caller, replacing the current binary
  -- `subscription_tier != 'free'` check.
  can_view_contacts BOOLEAN NOT NULL DEFAULT FALSE,            -- contact_name / email / phone
  can_view_documents BOOLEAN NOT NULL DEFAULT FALSE,            -- document_urls
  can_view_eligibility_criteria BOOLEAN NOT NULL DEFAULT FALSE,
  can_view_evaluation_criteria BOOLEAN NOT NULL DEFAULT FALSE,
  can_view_unverified BOOLEAN NOT NULL DEFAULT FALSE,           -- see authenticity_status='unverified' rows
  daily_match_alerts_cap INTEGER NOT NULL DEFAULT 0,            -- 0 = no alerts; 999 = unlimited

  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_by UUID REFERENCES public.users(id)
);

-- Seed canonical tiers from ROADMAP_2026_Q3.md §1.
-- ON CONFLICT DO NOTHING so re-running the migration is safe.
INSERT INTO public.tender_tier_config (
  tier, display_name, price_ngwee, billing_period_days, sort_order, marketing_blurb,
  is_highlighted,
  can_view_contacts, can_view_documents,
  can_view_eligibility_criteria, can_view_evaluation_criteria,
  can_view_unverified, daily_match_alerts_cap
) VALUES
  (
    'free', 'Tender Watcher', 0, 30, 0,
    'Browse verified tenders. See titles, sectors, closing dates.',
    FALSE,
    FALSE, FALSE, FALSE, FALSE, FALSE, 0
  ),
  (
    'pro', 'Tender Pro', 50000, 30, 1,
    'Full procurement contact + document access. Daily match alerts.',
    TRUE,
    TRUE, TRUE, TRUE, TRUE, TRUE, 5
  ),
  (
    'plus', 'Tender Plus', 150000, 30, 2,
    'Everything in Pro plus extended match alerts and priority verification queue.',
    FALSE,
    TRUE, TRUE, TRUE, TRUE, TRUE, 15
  ),
  (
    'elite', 'Tender Elite', 500000, 30, 3,
    'Everything in Plus plus expert-consultation credits and a named bid coach.',
    FALSE,
    TRUE, TRUE, TRUE, TRUE, TRUE, 999
  )
ON CONFLICT (tier) DO NOTHING;

-- ── RLS ─────────────────────────────────────────────────────────────────
-- Public read so the pricing page can render without auth. Writes are
-- admin-only (no INSERT/UPDATE/DELETE policy created, which blocks
-- everyone except superadmin role from changing rows).
ALTER TABLE public.tender_tier_config ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tender_tier_config_select_public ON public.tender_tier_config;
CREATE POLICY tender_tier_config_select_public
  ON public.tender_tier_config
  FOR SELECT TO public
  USING (TRUE);

DROP POLICY IF EXISTS tender_tier_config_admin_write ON public.tender_tier_config;
CREATE POLICY tender_tier_config_admin_write
  ON public.tender_tier_config
  FOR ALL TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid()
        AND u.role IN ('admin', 'superadmin')
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid()
        AND u.role IN ('admin', 'superadmin')
    )
  );

-- Trigger to keep updated_at honest.
CREATE OR REPLACE FUNCTION public._tender_tier_config_touch_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_tender_tier_config_touch ON public.tender_tier_config;
CREATE TRIGGER trg_tender_tier_config_touch
  BEFORE UPDATE ON public.tender_tier_config
  FOR EACH ROW EXECUTE FUNCTION public._tender_tier_config_touch_updated_at();

COMMIT;
