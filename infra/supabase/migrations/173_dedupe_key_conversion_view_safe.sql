-- 173_dedupe_key_conversion_view_safe.sql
-- (renumbered from 170 — it collided with 170_content_post_metadata_merge.sql
-- before either was applied to prod; see tests/test_migration_prefixes_unique.py)
--
-- PURPOSE
-- -------
-- Complete migration 169's dedupe_key conversion in environments where it
-- cannot succeed. 169's DO block issues
--     ALTER TABLE public.jobs DROP COLUMN IF EXISTS dedupe_key;
-- without handling dependents, but jobs_user_facing (migration 134) selects
-- dedupe_key, so wherever the conversion branch actually fires (plain TEXT
-- column from 140, i.e. non-prod builds) the DROP raises 2BP01
-- ("cannot drop column ... because other objects depend on it") and the
-- whole transaction rolls back. Production is unaffected: its column is
-- already GENERATED ALWAYS, so 169's guard skips the branch there.
--
-- This migration re-runs the same conversion but drops the dependent views
-- first and recreates them (definitions verbatim from 134) afterwards.
-- Environments stuck on 169's failure should mark 169 applied and run this
-- instead; environments where 169 succeeded (prod) hit only no-op guards.
--
-- APPLIES AFTER: 169_dedupe_key_generated_canonical.sql

BEGIN;

DO $mig$
DECLARE
    gen "char";
BEGIN
    SELECT a.attgenerated INTO gen
    FROM pg_attribute a
    WHERE a.attrelid = 'public.jobs'::regclass
      AND a.attname = 'dedupe_key'
      AND NOT a.attisdropped;

    IF NOT FOUND OR gen <> 's' THEN
        -- Plain column from 140 (or missing): replace with the generated
        -- column. Dependent views must go first (they are recreated below);
        -- DROP COLUMN also drops idx_jobs_dedupe_key_active, recreated at
        -- the end of this migration.
        DROP VIEW IF EXISTS public.public_jobs;
        DROP VIEW IF EXISTS public.jobs_user_facing;
        ALTER TABLE public.jobs DROP COLUMN IF EXISTS dedupe_key;
        ALTER TABLE public.jobs ADD COLUMN dedupe_key text GENERATED ALWAYS AS (
            lower(trim(both from title))
            || '|' || lower(trim(both from coalesce(company, '')))
            || '|' || lower(trim(both from coalesce(location, '')))
        ) STORED;
    END IF;

    -- Recreate the views only when the conversion branch dropped them
    -- (or they are otherwise missing). Definitions verbatim from 134.
    IF to_regclass('public.jobs_user_facing') IS NULL THEN
        EXECUTE $view$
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
          FROM public.jobs j
        $view$;
    END IF;

    IF to_regclass('public.public_jobs') IS NULL THEN
        EXECUTE $view$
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
                     OR (admin_published = true)))
        $view$;
    END IF;
END $mig$;

CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_dedupe_key_active
    ON public.jobs (dedupe_key)
    WHERE is_active = true;

COMMIT;
