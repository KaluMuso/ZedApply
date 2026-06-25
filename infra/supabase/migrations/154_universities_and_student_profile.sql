-- Migration: 154_universities_and_student_profile.sql
-- Description: Normalized Zambian university registry + student profile
-- fields on users. Wires student_verifications to universities (PR U2).
-- Roadmap: docs/ROADMAP_2026_Q3.md ┬º4

BEGIN;

-- ΓöÇΓöÇ 1. universities registry ΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇ
CREATE TABLE IF NOT EXISTS public.universities (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name          TEXT NOT NULL UNIQUE,
  slug          TEXT NOT NULL UNIQUE,
  short_name    TEXT,
  type          TEXT NOT NULL DEFAULT 'other'
    CHECK (type IN ('public', 'private', 'college', 'other')),
  province      TEXT,
  city          TEXT,
  website       TEXT,
  email_domain  TEXT,
  is_active     BOOLEAN NOT NULL DEFAULT TRUE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_universities_active
  ON public.universities(is_active) WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_universities_name
  ON public.universities(name);

-- ΓöÇΓöÇ 2. Student profile columns on users ΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇ
ALTER TABLE public.users
  ADD COLUMN IF NOT EXISTS university_id UUID REFERENCES public.universities(id),
  ADD COLUMN IF NOT EXISTS study_field TEXT,
  ADD COLUMN IF NOT EXISTS year_of_study SMALLINT,
  ADD COLUMN IF NOT EXISTS expected_graduation_date DATE,
  ADD COLUMN IF NOT EXISTS student_onboarding_completed BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE public.users
  DROP CONSTRAINT IF EXISTS users_year_of_study_check;
ALTER TABLE public.users
  ADD CONSTRAINT users_year_of_study_check
  CHECK (year_of_study IS NULL OR year_of_study BETWEEN 1 AND 8);

-- ΓöÇΓöÇ 3. Link verification attempts to registry ΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇ
ALTER TABLE public.student_verifications
  ADD COLUMN IF NOT EXISTS university_id UUID REFERENCES public.universities(id);

CREATE INDEX IF NOT EXISTS idx_student_verifications_university
  ON public.student_verifications(university_id)
  WHERE university_id IS NOT NULL;

-- ΓöÇΓöÇ 4. RLS (public read active; admin write) ΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇ
ALTER TABLE public.universities ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS universities_select_active ON public.universities;
CREATE POLICY universities_select_active
  ON public.universities
  FOR SELECT
  USING (is_active = TRUE);

DROP POLICY IF EXISTS universities_admin_all ON public.universities;
CREATE POLICY universities_admin_all
  ON public.universities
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

CREATE OR REPLACE FUNCTION public._universities_touch_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_universities_touch ON public.universities;
CREATE TRIGGER trg_universities_touch
  BEFORE UPDATE ON public.universities
  FOR EACH ROW EXECUTE FUNCTION public._universities_touch_updated_at();

-- ΓöÇΓöÇ 5. Seed Zambian institutions (idempotent) ΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇΓöÇ
INSERT INTO public.universities (name, slug, short_name, type, province, city)
VALUES
  ('University of Zambia', 'university-of-zambia', 'UNZA', 'public', 'Lusaka', 'Lusaka'),
  ('Copperbelt University', 'copperbelt-university', 'CBU', 'public', 'Copperbelt', 'Kitwe'),
  ('Mulungushi University', 'mulungushi-university', NULL, 'public', 'Central', 'Kabwe'),
  ('University of Lusaka', 'university-of-lusaka', 'UNILUS', 'private', 'Lusaka', 'Lusaka'),
  ('Cavendish University Zambia', 'cavendish-university-zambia', NULL, 'private', 'Lusaka', 'Lusaka'),
  ('ZCAS University', 'zcas-university', 'ZCAS', 'private', 'Lusaka', 'Lusaka'),
  ('DMI St Eugene University', 'dmi-st-eugene-university', 'DMI', 'private', 'Eastern', 'Chipata'),
  ('Evelyn Hone College', 'evelyn-hone-college', NULL, 'college', 'Lusaka', 'Lusaka'),
  ('Rusangu University', 'rusangu-university', NULL, 'private', 'Southern', 'Monze'),
  ('Northrise University', 'northrise-university', NULL, 'private', 'Copperbelt', 'Ndola'),
  ('Chreso University', 'chreso-university', NULL, 'private', 'Lusaka', 'Lusaka'),
  ('Texila American University Zambia', 'texila-american-university-zambia', 'TAU', 'private', 'Lusaka', 'Lusaka'),
  ('Lusaka Apex Medical University', 'lusaka-apex-medical-university', 'LAMU', 'private', 'Lusaka', 'Lusaka'),
  ('Palabana University', 'palabana-university', NULL, 'private', 'Lusaka', 'Lusaka'),
  ('Zambian Open University', 'zambian-open-university', 'ZAOU', 'public', 'Lusaka', 'Lusaka'),
  ('Levy Mwanawasa Medical University', 'levy-mwanawasa-medical-university', 'LMMU', 'public', 'Copperbelt', 'Ndola'),
  ('Livingstone International University', 'livingstone-international-university', NULL, 'private', 'Southern', 'Livingstone'),
  ('Information and Communications University of Zambia', 'information-and-communications-university-of-zambia', 'ICUZ', 'private', 'Lusaka', 'Lusaka')
ON CONFLICT (slug) DO NOTHING;

COMMIT;