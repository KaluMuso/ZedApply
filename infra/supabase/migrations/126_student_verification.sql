-- Migration: 126_student_verification.sql
-- Description: Student-onboarding foundation. Adds is_student/verification
-- status flags to users, plus a per-attempt student_verifications table for
-- the admin review queue.
-- Roadmap: docs/ROADMAP_2026_Q3.md §4 (student / internship)

BEGIN;

-- ── 1. Per-user student flags on users ──────────────────────────────────
ALTER TABLE public.users
  ADD COLUMN IF NOT EXISTS is_student BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS student_verification_status TEXT;

-- Allowed values: NULL (never applied), 'pending', 'approved', 'rejected'.
-- We use TEXT not ENUM so adding 'expired' later doesn't need a migration.
ALTER TABLE public.users
  DROP CONSTRAINT IF EXISTS users_student_verification_status_check;
ALTER TABLE public.users
  ADD CONSTRAINT users_student_verification_status_check
  CHECK (student_verification_status IS NULL
         OR student_verification_status IN ('pending', 'approved', 'rejected'));

-- ── 2. Per-attempt verification records ─────────────────────────────────
-- One row per submission. Users can re-submit after rejection.
CREATE TABLE IF NOT EXISTS public.student_verifications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,

  -- Self-reported (admin can override during review)
  institution_name TEXT,
  course_of_study TEXT,
  expected_graduation_year INTEGER,

  -- Storage: path within the 'student-ids' Supabase Storage bucket.
  -- We store the path not the URL so signed-URL generation can rotate
  -- without touching the row.
  photo_storage_path TEXT NOT NULL,

  -- Review state
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'approved', 'rejected')),
  rejection_reason TEXT,
  reviewer_notes TEXT,

  -- Bookkeeping
  reviewed_by_user_id UUID REFERENCES public.users(id),
  reviewed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_student_verifications_status
  ON public.student_verifications(status) WHERE status = 'pending';

CREATE INDEX IF NOT EXISTS idx_student_verifications_user
  ON public.student_verifications(user_id, created_at DESC);

-- ── 3. RLS ──────────────────────────────────────────────────────────────
ALTER TABLE public.student_verifications ENABLE ROW LEVEL SECURITY;

-- User sees their own attempts (for the /me/student-verification GET).
DROP POLICY IF EXISTS student_verifications_select_own ON public.student_verifications;
CREATE POLICY student_verifications_select_own
  ON public.student_verifications
  FOR SELECT TO authenticated
  USING (user_id = auth.uid());

-- User inserts their own attempts. Endpoint also enforces this via
-- get_current_user_id, but RLS is the belt-and-braces guard.
DROP POLICY IF EXISTS student_verifications_insert_own ON public.student_verifications;
CREATE POLICY student_verifications_insert_own
  ON public.student_verifications
  FOR INSERT TO authenticated
  WITH CHECK (user_id = auth.uid());

-- Admin sees + writes everything.
DROP POLICY IF EXISTS student_verifications_admin_all ON public.student_verifications;
CREATE POLICY student_verifications_admin_all
  ON public.student_verifications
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

-- ── 4. updated_at touch ─────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION public._student_verifications_touch_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_student_verifications_touch ON public.student_verifications;
CREATE TRIGGER trg_student_verifications_touch
  BEFORE UPDATE ON public.student_verifications
  FOR EACH ROW EXECUTE FUNCTION public._student_verifications_touch_updated_at();

-- ── 5. Internship feed index ────────────────────────────────────────────
-- employment_type='internship' already exists as a string value (10 rows
-- in prod at migration time). Add a partial index so the /internships
-- feed scan stays cheap as the corpus grows.
CREATE INDEX IF NOT EXISTS idx_jobs_internships
  ON public.jobs(closing_date)
  WHERE employment_type = 'internship' AND is_active = true;

COMMIT;
