-- 198: free courses / skills programmes are non-jobs even when labelled
-- internship/apprenticeship/industrial_attachment (owner decision 2026-11-29).
-- Replaces ONLY public.is_non_job_title (same signature); match_jobs_for_user
-- (194) calls it unchanged. Genuine internships / graduate trainee roles stay.
-- Mirror: apps/backend/app/services/non_job_listing.py
BEGIN;

CREATE OR REPLACE FUNCTION public.is_non_job_title(p_title TEXT, p_employment_type TEXT DEFAULT NULL)
RETURNS BOOLEAN LANGUAGE sql IMMUTABLE
  SET search_path = public, pg_catalog
AS $$
    SELECT
        -- strong course signals: hidden for every employment_type
        COALESCE(p_title, '') ~* '(^|[^a-z0-9])(free\s+(\d+[\s-]*(month|week|day)s?\s+)?(online\s+)?(skills?\s+)?(programme|program|course|training|workshop|webinar|bootcamp)|(skills?|short|online|certificate|certification)\s+(programme|program|course)s?|\d+[\s-]*(month|week|day)s?\s+(skills?|training)\s+(programme|program|course)|101|webinar|masterclass|bootcamp|workshop|scholarship|bursary|enrol(l)?ment\s+open|course\s+registration|open\s+day)([^a-z0-9]|$)'
        OR (
            lower(COALESCE(p_employment_type, '')) NOT IN ('internship', 'apprenticeship', 'industrial_attachment')
            AND COALESCE(p_title, '') ~* '(^|[^a-z])(free\s+(\d+[\s-]*(month|week|day)s?\s+)?(online\s+)?(skills?\s+)?(programme|program|course|training|workshop|webinar|bootcamp)|(skills?|training|learning|online|short|certificate|certification)\s+(programme|program|course)s?|webinar|masterclass|bootcamp|workshop|scholarship|bursary|fellowship\s+programme|enrol(l)?ment\s+open|course\s+registration|open\s+day)([^a-z]|$)'
        );
$$;

COMMIT;
