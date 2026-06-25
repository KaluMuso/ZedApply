-- Migration: 149_institutions_skills_pipeline.sql
-- Description: Government skills pipeline foundation — institutions, cohorts,
-- bulk invite/member tracking, and placement outcomes for institutional dashboards.
-- Roadmap: ZedApply Skills Pipeline Phases 1–8

BEGIN;

-- ── 1. Training institutions ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.institutions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  slug TEXT NOT NULL UNIQUE,
  institution_type TEXT NOT NULL DEFAULT 'tvet'
    CHECK (institution_type IN (
      'university', 'tvet', 'trades_college', 'vocational_centre',
      'youth_resource_centre', 'government_agency', 'ngo', 'other'
    )),
  province TEXT,
  district TEXT,
  contact_email TEXT,
  contact_phone TEXT,
  website TEXT,
  partner_program TEXT,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_institutions_type_active
  ON public.institutions(institution_type) WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_institutions_province
  ON public.institutions(province) WHERE province IS NOT NULL;

-- ── 2. Cohorts (graduating classes / intakes) ───────────────────────────
CREATE TABLE IF NOT EXISTS public.cohorts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  label TEXT,
  program_type TEXT,
  graduation_date DATE,
  status TEXT NOT NULL DEFAULT 'active'
    CHECK (status IN ('draft', 'active', 'graduated', 'archived')),
  expected_headcount INTEGER,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (institution_id, name)
);

CREATE INDEX IF NOT EXISTS idx_cohorts_institution_status
  ON public.cohorts(institution_id, status);

-- ── 3. Institution membership (students + staff) ───────────────────────
CREATE TABLE IF NOT EXISTS public.institution_members (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  cohort_id UUID REFERENCES public.cohorts(id) ON DELETE SET NULL,
  role TEXT NOT NULL DEFAULT 'student'
    CHECK (role IN ('student', 'counselor', 'admin')),
  status TEXT NOT NULL DEFAULT 'invited'
    CHECK (status IN ('invited', 'active', 'graduated', 'withdrawn')),
  joined_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (institution_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_institution_members_cohort
  ON public.institution_members(cohort_id) WHERE cohort_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_institution_members_user
  ON public.institution_members(user_id);

CREATE INDEX IF NOT EXISTS idx_institution_members_institution_role
  ON public.institution_members(institution_id, role);

-- ── 4. Bulk invite tokens (cohort onboarding) ───────────────────────────
CREATE TABLE IF NOT EXISTS public.institution_invites (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  institution_id UUID NOT NULL REFERENCES public.institutions(id) ON DELETE CASCADE,
  cohort_id UUID REFERENCES public.cohorts(id) ON DELETE SET NULL,
  token TEXT NOT NULL UNIQUE,
  phone TEXT,
  email TEXT,
  full_name TEXT,
  expires_at TIMESTAMPTZ NOT NULL,
  redeemed_by_user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
  redeemed_at TIMESTAMPTZ,
  created_by_user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_institution_invites_token
  ON public.institution_invites(token) WHERE redeemed_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_institution_invites_institution
  ON public.institution_invites(institution_id, cohort_id);

-- ── 5. Placement outcomes (employment / apprenticeship tracking) ──────
CREATE TABLE IF NOT EXISTS public.placement_outcomes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  institution_id UUID REFERENCES public.institutions(id) ON DELETE SET NULL,
  cohort_id UUID REFERENCES public.cohorts(id) ON DELETE SET NULL,
  placement_type TEXT NOT NULL
    CHECK (placement_type IN (
      'employment', 'apprenticeship', 'internship',
      'industrial_attachment', 'graduate_placement'
    )),
  employer_name TEXT,
  job_id UUID REFERENCES public.jobs(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'matched'
    CHECK (status IN ('matched', 'applied', 'interviewing', 'placed', 'confirmed', 'withdrawn')),
  placed_at TIMESTAMPTZ,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_placement_outcomes_institution
  ON public.placement_outcomes(institution_id, cohort_id);

CREATE INDEX IF NOT EXISTS idx_placement_outcomes_user
  ON public.placement_outcomes(user_id, created_at DESC);

-- ── 6. updated_at triggers ─────────────────────────────────────────────
CREATE OR REPLACE FUNCTION public._touch_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_institutions_touch ON public.institutions;
CREATE TRIGGER trg_institutions_touch
  BEFORE UPDATE ON public.institutions
  FOR EACH ROW EXECUTE FUNCTION public._touch_updated_at();

DROP TRIGGER IF EXISTS trg_cohorts_touch ON public.cohorts;
CREATE TRIGGER trg_cohorts_touch
  BEFORE UPDATE ON public.cohorts
  FOR EACH ROW EXECUTE FUNCTION public._touch_updated_at();

DROP TRIGGER IF EXISTS trg_institution_members_touch ON public.institution_members;
CREATE TRIGGER trg_institution_members_touch
  BEFORE UPDATE ON public.institution_members
  FOR EACH ROW EXECUTE FUNCTION public._touch_updated_at();

DROP TRIGGER IF EXISTS trg_placement_outcomes_touch ON public.placement_outcomes;
CREATE TRIGGER trg_placement_outcomes_touch
  BEFORE UPDATE ON public.placement_outcomes
  FOR EACH ROW EXECUTE FUNCTION public._touch_updated_at();

-- ── 7. RLS ──────────────────────────────────────────────────────────────
ALTER TABLE public.institutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cohorts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.institution_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.institution_invites ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.placement_outcomes ENABLE ROW LEVEL SECURITY;

-- Institutions: staff can read their org; platform admins read all.
DROP POLICY IF EXISTS institutions_staff_select ON public.institutions;
CREATE POLICY institutions_staff_select ON public.institutions
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.institution_members im
      WHERE im.institution_id = institutions.id
        AND im.user_id = auth.uid()
        AND im.role IN ('counselor', 'admin')
        AND im.status = 'active'
    )
    OR EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

DROP POLICY IF EXISTS institutions_admin_all ON public.institutions;
CREATE POLICY institutions_admin_all ON public.institutions
  FOR ALL TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

-- Cohorts: institution staff read; admins write.
DROP POLICY IF EXISTS cohorts_staff_select ON public.cohorts;
CREATE POLICY cohorts_staff_select ON public.cohorts
  FOR SELECT TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.institution_members im
      WHERE im.institution_id = cohorts.institution_id
        AND im.user_id = auth.uid()
        AND im.role IN ('counselor', 'admin')
        AND im.status = 'active'
    )
    OR EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

DROP POLICY IF EXISTS cohorts_admin_all ON public.cohorts;
CREATE POLICY cohorts_admin_all ON public.cohorts
  FOR ALL TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

-- Members: users see own row; staff see institution; admins all.
DROP POLICY IF EXISTS institution_members_select ON public.institution_members;
CREATE POLICY institution_members_select ON public.institution_members
  FOR SELECT TO authenticated
  USING (
    user_id = auth.uid()
    OR EXISTS (
      SELECT 1 FROM public.institution_members im
      WHERE im.institution_id = institution_members.institution_id
        AND im.user_id = auth.uid()
        AND im.role IN ('counselor', 'admin')
        AND im.status = 'active'
    )
    OR EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

DROP POLICY IF EXISTS institution_members_admin_all ON public.institution_members;
CREATE POLICY institution_members_admin_all ON public.institution_members
  FOR ALL TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

-- Invites: admins only (service role writes via backend).
DROP POLICY IF EXISTS institution_invites_admin_all ON public.institution_invites;
CREATE POLICY institution_invites_admin_all ON public.institution_invites
  FOR ALL TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

-- Placement outcomes: user sees own; staff sees institution.
DROP POLICY IF EXISTS placement_outcomes_select ON public.placement_outcomes;
CREATE POLICY placement_outcomes_select ON public.placement_outcomes
  FOR SELECT TO authenticated
  USING (
    user_id = auth.uid()
    OR EXISTS (
      SELECT 1 FROM public.institution_members im
      WHERE im.institution_id = placement_outcomes.institution_id
        AND im.user_id = auth.uid()
        AND im.role IN ('counselor', 'admin')
        AND im.status = 'active'
    )
    OR EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

DROP POLICY IF EXISTS placement_outcomes_admin_all ON public.placement_outcomes;
CREATE POLICY placement_outcomes_admin_all ON public.placement_outcomes
  FOR ALL TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  )
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.users u
      WHERE u.id = auth.uid() AND u.role IN ('admin', 'superadmin')
    )
  );

COMMIT;
