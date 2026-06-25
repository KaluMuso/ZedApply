-- 150: Government Skills & Apprenticeship Pipeline
-- Institutional mapping, cohort onboarding, placement tracking, employer integration.

BEGIN;

-- ── 1. Training institutions (TEVETA, colleges, NAP, etc.) ────────────────

CREATE TABLE IF NOT EXISTS public.training_institutions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    institution_type TEXT NOT NULL CHECK (institution_type IN (
        'teveta', 'technical_college', 'trade_school',
        'youth_resource_centre', 'government_program', 'nap_apprenticeship'
    )),
    province TEXT,
    district TEXT,
    address TEXT,
    contact_email TEXT,
    contact_phone TEXT,
    website TEXT,
    programs TEXT[] NOT NULL DEFAULT '{}',
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_training_institutions_type
    ON public.training_institutions (institution_type);
CREATE INDEX IF NOT EXISTS idx_training_institutions_province
    ON public.training_institutions (province);

COMMENT ON TABLE public.training_institutions IS
    'TEVETA colleges, trade schools, youth centres, NAP apprenticeship hosts.';

-- ── 2. Institution admins ───────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.institution_admins (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES public.training_institutions(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'coordinator', 'viewer')),
    invited_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    accepted_at TIMESTAMPTZ,
    UNIQUE (institution_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_institution_admins_user
    ON public.institution_admins (user_id);

ALTER TABLE public.institution_admins ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS institution_admins_self ON public.institution_admins;
CREATE POLICY institution_admins_self ON public.institution_admins
    FOR SELECT TO authenticated
    USING (user_id = auth.uid());

-- ── 3. Cohorts ──────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.institution_cohorts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id UUID NOT NULL REFERENCES public.training_institutions(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    program_name TEXT,
    graduation_year INTEGER,
    expected_size INTEGER,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN (
        'draft', 'importing', 'active', 'graduated', 'archived'
    )),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_institution_cohorts_institution
    ON public.institution_cohorts (institution_id, status);

-- ── 4. CSV import runs ───────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.cohort_imports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cohort_id UUID NOT NULL REFERENCES public.institution_cohorts(id) ON DELETE CASCADE,
    uploaded_by_user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
    filename TEXT,
    row_count INTEGER NOT NULL DEFAULT 0,
    processed_count INTEGER NOT NULL DEFAULT 0,
    error_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
        'pending', 'processing', 'completed', 'failed'
    )),
    error_log JSONB NOT NULL DEFAULT '[]'::jsonb,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_cohort_imports_cohort
    ON public.cohort_imports (cohort_id, created_at DESC);

-- ── 5. Cohort members (students) ────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.cohort_members (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cohort_id UUID NOT NULL REFERENCES public.institution_cohorts(id) ON DELETE CASCADE,
    user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
    student_number TEXT,
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT,
    program TEXT,
    trade TEXT,
    year_of_study INTEGER,
    skills TEXT[] NOT NULL DEFAULT '{}',
    placement_status TEXT NOT NULL DEFAULT 'pending' CHECK (placement_status IN (
        'pending', 'matched', 'placed', 'employed', 'not_seeking'
    )),
    import_id UUID REFERENCES public.cohort_imports(id) ON DELETE SET NULL,
    cv_id UUID REFERENCES public.cvs(id) ON DELETE SET NULL,
    onboarding_whatsapp_sent_at TIMESTAMPTZ,
    matched_at TIMESTAMPTZ,
    placed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (cohort_id, phone)
);

CREATE INDEX IF NOT EXISTS idx_cohort_members_cohort
    ON public.cohort_members (cohort_id, placement_status);
CREATE INDEX IF NOT EXISTS idx_cohort_members_user
    ON public.cohort_members (user_id) WHERE user_id IS NOT NULL;

-- ── 6. Placement outcomes (analytics) ───────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.placement_outcomes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cohort_member_id UUID NOT NULL REFERENCES public.cohort_members(id) ON DELETE CASCADE,
    user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
    job_id UUID REFERENCES public.jobs(id) ON DELETE SET NULL,
    employer_id UUID REFERENCES public.employers(id) ON DELETE SET NULL,
    outcome_type TEXT NOT NULL CHECK (outcome_type IN (
        'apprenticeship', 'internship', 'industrial_attachment',
        'graduate_placement', 'full_time_employment'
    )),
    status TEXT NOT NULL DEFAULT 'applied' CHECK (status IN (
        'applied', 'shortlisted', 'interview', 'offered',
        'accepted', 'declined', 'withdrawn'
    )),
    sector TEXT,
    province TEXT,
    placed_at TIMESTAMPTZ,
    time_to_placement_days INTEGER,
    recorded_by_user_id UUID REFERENCES public.users(id) ON DELETE SET NULL,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_placement_outcomes_member
    ON public.placement_outcomes (cohort_member_id);
CREATE INDEX IF NOT EXISTS idx_placement_outcomes_sector
    ON public.placement_outcomes (sector) WHERE sector IS NOT NULL;

-- ── 7. Employer cohort requests ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.employer_cohort_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employer_id UUID NOT NULL REFERENCES public.employers(id) ON DELETE CASCADE,
    institution_id UUID REFERENCES public.training_institutions(id) ON DELETE SET NULL,
    program_trade TEXT NOT NULL,
    headcount INTEGER NOT NULL CHECK (headcount > 0),
    placement_type TEXT NOT NULL CHECK (placement_type IN (
        'apprenticeship', 'internship', 'industrial_attachment', 'graduate_placement'
    )),
    message TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN (
        'pending', 'accepted', 'declined', 'fulfilled'
    )),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_employer_cohort_requests_employer
    ON public.employer_cohort_requests (employer_id, status);

-- ── 8. Employer talent shortlists ───────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.employer_talent_shortlists (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employer_id UUID NOT NULL REFERENCES public.employers(id) ON DELETE CASCADE,
    cohort_member_id UUID NOT NULL REFERENCES public.cohort_members(id) ON DELETE CASCADE,
    note TEXT,
    created_by_user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (employer_id, cohort_member_id)
);

-- ── 9. Apprenticeship / placement job index ─────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_jobs_placement_types
    ON public.jobs (closing_date)
    WHERE is_active = TRUE
      AND employment_type IN (
          'internship', 'apprenticeship', 'industrial_attachment',
          'graduate_placement', 'part_time', 'temporary'
      );

COMMENT ON INDEX public.idx_jobs_placement_types IS
    'Feed for apprenticeship matching engine (Phase 3).';

-- ── 10. Users link to institution (optional) ────────────────────────────────

ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS training_institution_id UUID
        REFERENCES public.training_institutions(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_users_training_institution
    ON public.users (training_institution_id)
    WHERE training_institution_id IS NOT NULL;

-- ── 11. Seed: Zambian training institutions ───────────────────────────────

INSERT INTO public.training_institutions (
    name, slug, institution_type, province, district, programs, is_verified
) VALUES
    ('TEVETA Secretariat', 'teveta-secretariat', 'teveta', 'Lusaka', 'Lusaka',
     ARRAY['Policy & Standards'], TRUE),
    ('Lusaka Vocational Training Centre', 'lvtc', 'technical_college', 'Lusaka', 'Lusaka',
     ARRAY['Electrical', 'Plumbing', 'Motor Vehicle Mechanics', 'Welding'], TRUE),
    ('Ndola Technical College', 'ndola-technical', 'technical_college', 'Copperbelt', 'Ndola',
     ARRAY['Electrical Installation', 'Refrigeration', 'Fabrication'], TRUE),
    ('Kitwe Technical College', 'kitwe-technical', 'technical_college', 'Copperbelt', 'Kitwe',
     ARRAY['Mining Mechanics', 'Electrical', 'Auto Mechanics'], TRUE),
    ('Luanshya Technical and Business College', 'luanshya-tbc', 'technical_college', 'Copperbelt', 'Luanshya',
     ARRAY['Business Studies', 'Electrical', 'ICT'], TRUE),
    ('Kabwe Trades Training Institute', 'kabwe-trades', 'trade_school', 'Central', 'Kabwe',
     ARRAY['Carpentry', 'Bricklaying', 'Plumbing'], TRUE),
    ('Chibombo Trades Training Institute', 'chibombo-trades', 'trade_school', 'Central', 'Chibombo',
     ARRAY['Agriculture Mechanics', 'Welding'], TRUE),
    ('Livingstone Institute of Business and Engineering Studies', 'libes', 'technical_college', 'Southern', 'Livingstone',
     ARRAY['Engineering', 'Business', 'Tourism'], TRUE),
    ('Zambia Institute of Business Studies and Industrial Practice', 'zibsip', 'technical_college', 'Lusaka', 'Lusaka',
     ARRAY['Industrial Practice', 'Business Administration'], TRUE),
    ('National Apprenticeship Programme (NAP)', 'nap-zambia', 'nap_apprenticeship', 'Lusaka', 'Lusaka',
     ARRAY['All Trades'], TRUE),
    ('Youth Resource Centre — Lusaka', 'yrc-lusaka', 'youth_resource_centre', 'Lusaka', 'Lusaka',
     ARRAY['Life Skills', 'Entrepreneurship'], FALSE),
    ('Youth Resource Centre — Kitwe', 'yrc-kitwe', 'youth_resource_centre', 'Copperbelt', 'Kitwe',
     ARRAY['Life Skills', 'Entrepreneurship'], FALSE),
    ('Ministry of Youth Sport and Arts — Skills Training', 'mysa-skills', 'government_program', 'Lusaka', 'Lusaka',
     ARRAY['Youth Empowerment'], TRUE)
ON CONFLICT (slug) DO NOTHING;

COMMIT;
