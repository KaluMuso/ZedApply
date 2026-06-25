-- Migration: 150_apprenticeship_placement_indexes.sql
-- Description: Feed indexes for apprenticeship / industrial attachment jobs
-- and cohort analytics helper view.

BEGIN;

-- Partial indexes for placement-type job feeds (employment_type is app-validated text).
CREATE INDEX IF NOT EXISTS idx_jobs_apprenticeships
  ON public.jobs(closing_date)
  WHERE employment_type = 'apprenticeship' AND is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_jobs_industrial_attachments
  ON public.jobs(closing_date)
  WHERE employment_type = 'industrial_attachment' AND is_active = TRUE;

-- Counselor dashboard: cohort member counts by status.
CREATE OR REPLACE VIEW public.cohort_member_stats AS
SELECT
  c.id AS cohort_id,
  c.institution_id,
  c.name AS cohort_name,
  c.status AS cohort_status,
  COUNT(im.id) FILTER (WHERE im.role = 'student') AS total_students,
  COUNT(im.id) FILTER (WHERE im.role = 'student' AND im.status = 'active') AS active_students,
  COUNT(im.id) FILTER (WHERE im.role = 'student' AND im.status = 'graduated') AS graduated_students,
  COUNT(im.id) FILTER (WHERE im.role = 'student' AND im.status = 'invited') AS invited_students
FROM public.cohorts c
LEFT JOIN public.institution_members im ON im.cohort_id = c.id
GROUP BY c.id, c.institution_id, c.name, c.status;

COMMIT;
