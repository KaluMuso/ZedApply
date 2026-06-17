-- Hotfix: add company_id to jobs_user_facing so PostgREST can follow
-- the FK join to companies.  Migration 118 inadvertently dropped it
-- when recreating the view.  PR Y1f (#356) added
--   .select("*, companies(slug)")
-- to the /jobs endpoint, but without company_id in the view PostgREST
-- returns PGRST200 ("no relationship found").  The backend's retry loop
-- mis-classifies the string error code as retryable, degrades to empty,
-- and the public /jobs feed shows 0 open roles.
--
-- This migration recreates both views with company_id included.

BEGIN;

-- Step 1: drop dependent views.
DROP VIEW IF EXISTS public.public_jobs;
DROP VIEW IF EXISTS public.jobs_user_facing;

-- Step 2: recreate jobs_user_facing WITH company_id.
CREATE VIEW public.jobs_user_facing AS
SELECT id,
       title,
       company,
       company_id,
       location,
       description,
       requirements,
       salary_min,
       salary_max,
       apply_url,
       apply_email,
       source,
       source_url,
       quality_score,
       embedding,
       closing_date,
       is_active,
       posted_at,
       created_at,
       updated_at,
       employment_type,
       work_arrangement,
       benefits,
       tools_tech_stack,
       application_instructions,
       interview_process,
       company_description,
       reference_number,
       currency,
       pay_frequency,
       updated_by_user_id,
       admin_review_reason,
       admin_reviewed_at,
       admin_reviewed_by_user_id,
       experience_min_years,
       experience_max_years,
       seniority_level,
       qualifications_required,
       apply_source,
       enrichment_attempted_at,
       is_review_required,
       review_reason,
       description_markdown,
       contact_phone,
       source_platform,
       original_source_url,
       contact_email,
       contact_whatsapp,
       is_enriched,
       scraping_sources,
       admin_published,
       deactivation_reason,
       parent_listing_signature,
       section_responsibilities,
       section_requirements,
       section_benefits,
       section_how_to_apply,
       section_about,
       description_html,
       section_html,
       deep_enriched_at,
       closed_at,
       closure_reason,
       dedupe_key,
       CASE
           WHEN ((is_active IS TRUE) AND ((closing_date IS NULL) OR (closing_date >= CURRENT_DATE))) THEN 'open'::text
           WHEN ((is_active IS FALSE) AND (updated_at >= (now() - '3 days'::interval))) THEN 'recently_closed'::text
           WHEN ((closing_date IS NOT NULL) AND (closing_date < CURRENT_DATE) AND (closing_date >= (CURRENT_DATE - '3 days'::interval))) THEN 'recently_closed'::text
           ELSE 'archived'::text
       END AS visibility_status
  FROM public.jobs j;

-- Step 3: recreate public_jobs with company_id too.
CREATE VIEW public.public_jobs AS
SELECT id,
       title,
       company,
       company_id,
       location,
       description,
       requirements,
       salary_min,
       salary_max,
       apply_url,
       apply_email,
       source,
       source_url,
       quality_score,
       embedding,
       closing_date,
       is_active,
       posted_at,
       created_at,
       updated_at,
       employment_type,
       work_arrangement,
       benefits,
       tools_tech_stack,
       application_instructions,
       interview_process,
       company_description,
       reference_number,
       currency,
       pay_frequency,
       updated_by_user_id,
       admin_review_reason,
       admin_reviewed_at,
       admin_reviewed_by_user_id,
       experience_min_years,
       experience_max_years,
       seniority_level,
       qualifications_required,
       apply_source,
       enrichment_attempted_at,
       is_review_required,
       review_reason,
       description_markdown,
       contact_phone,
       source_platform,
       original_source_url,
       contact_email,
       contact_whatsapp,
       is_enriched,
       scraping_sources,
       admin_published
  FROM public.jobs
 WHERE ((is_active = true)
        AND (COALESCE(is_review_required, false) = false)
        AND ((apply_url IS NOT NULL)
             OR (apply_email IS NOT NULL)
             OR (contact_phone IS NOT NULL)
             OR (admin_published = true)));

COMMIT;
