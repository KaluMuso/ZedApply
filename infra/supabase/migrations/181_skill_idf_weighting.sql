-- 181: IDF-weighted skills score (matching-quality #11).
--
-- Migration 178 made the skills component the discriminator (25/100) but every
-- required skill counts equally: score = (matched required)/(total required)*25.
-- The prod vocabulary is 2428 skills fragmented by over-specific phrases and
-- generic tokens ("management", "communication"), so a match on a ubiquitous
-- skill scores the same as a match on a rare, distinctive one.
--
-- This weights each required skill by its inverse document frequency:
--     idf = ln( (1 + active_jobs) / (1 + jobs_requiring_skill) ) + 1
-- ranging ~1.0 (skill on every job) to ~8 (skill on one job). The skills score
-- becomes SUM(idf of matched required) / SUM(idf of all required) * 25 — still
-- a 0..1 ratio times 25 (bounded 0..25, max unchanged when all required are
-- covered), but covering a distinctive skill now outscores a generic one.
--
-- idf lives in a materialized view refreshed nightly (skills/jobs churn slowly);
-- skills newer than the last refresh fall back to weight 1.0 via LEFT JOIN, so
-- matching never breaks on an un-refreshed skill. Everything else in
-- match_jobs_for_user is verbatim from 178.
--
-- ROLLBACK: re-apply the 178 match_jobs_for_user body in a higher-numbered
-- migration and DROP MATERIALIZED VIEW public.skill_idf.

BEGIN;

-- ── 1. skill_idf: inverse-document-frequency weight per skill ────────────
DROP MATERIALIZED VIEW IF EXISTS public.skill_idf CASCADE;

CREATE MATERIALIZED VIEW public.skill_idf AS
SELECT
    s.id AS skill_id,
    (
        ln(
            (1.0 + (
                SELECT COUNT(*) FROM jobs j
                 WHERE j.is_active = true
                   AND COALESCE(j.is_review_required, false) = false
            ))
            / (1.0 + COALESCE(df.n, 0))
        ) + 1.0
    )::REAL AS idf
FROM skills s
LEFT JOIN (
    SELECT js.skill_id, COUNT(DISTINCT js.job_id) AS n
    FROM job_skills js
    JOIN jobs j ON j.id = js.job_id
     AND j.is_active = true
     AND COALESCE(j.is_review_required, false) = false
    WHERE js.is_required = true
    GROUP BY js.skill_id
) df ON df.skill_id = s.id;

-- Unique index required for REFRESH ... CONCURRENTLY.
CREATE UNIQUE INDEX idx_skill_idf_skill_id ON public.skill_idf (skill_id);

GRANT SELECT ON public.skill_idf TO authenticated, service_role;

-- ── 2. refresh function + nightly pg_cron schedule (best-effort) ─────────
CREATE OR REPLACE FUNCTION public.refresh_skill_idf()
RETURNS void
LANGUAGE plpgsql
SET search_path = public, pg_catalog
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY public.skill_idf;
END;
$$;

GRANT EXECUTE ON FUNCTION public.refresh_skill_idf() TO service_role;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
        IF EXISTS (SELECT 1 FROM cron.job WHERE jobname = 'refresh-skill-idf') THEN
            PERFORM cron.unschedule('refresh-skill-idf');
        END IF;
        -- 02:15 UTC, just before deactivate_expired_jobs (02:30) so idf
        -- reflects the current active-job set.
        PERFORM cron.schedule(
            'refresh-skill-idf', '15 2 * * *', 'SELECT public.refresh_skill_idf()'
        );
    END IF;
EXCEPTION WHEN OTHERS THEN
    -- Scheduling is a nicety; the backend nightly batch can also call
    -- refresh_skill_idf(). Never fail the migration on a cron permission quirk.
    RAISE NOTICE 'skill_idf cron scheduling skipped: %', SQLERRM;
END
$$;

-- ── 3. match_jobs_for_user v7: IDF-weighted skills (only sk_score changed) ─
DROP FUNCTION IF EXISTS public.match_jobs_for_user(uuid, real, integer);

CREATE FUNCTION public.match_jobs_for_user(
    p_user_id    UUID,
    p_min_score  REAL    DEFAULT 50.0,
    p_limit      INTEGER DEFAULT 50
)
RETURNS TABLE (
    job_id            UUID,
    score             REAL,
    semantic_score    REAL,
    skills_score      REAL,
    experience_score  REAL,
    location_score    REAL,
    recency_score     REAL,
    matched_skills    TEXT[],
    missing_skills    TEXT[],
    explanation       TEXT,
    vector_score      REAL,
    skill_score       REAL,
    bonus_score       REAL,
    final_score       REAL
) LANGUAGE plpgsql STABLE
  SET search_path = public, pg_catalog
AS $$
DECLARE
    v_user_embedding VECTOR(768);
    v_user_skills    TEXT[];
    v_user_location  TEXT;
    v_user_years     INTEGER;
    v_hidden_employer TEXT;
BEGIN
    SELECT c.embedding INTO v_user_embedding
    FROM cvs c
    WHERE c.user_id = p_user_id AND c.is_primary = true
    LIMIT 1;

    IF v_user_embedding IS NULL THEN
        RAISE EXCEPTION 'User has no primary CV with embedding';
    END IF;

    SELECT COALESCE(ARRAY_AGG(s.name), ARRAY[]::TEXT[]) INTO v_user_skills
    FROM user_skills us
    JOIN skills s ON s.id = us.skill_id
    WHERE us.user_id = p_user_id;

    SELECT
        u.location::TEXT,
        COALESCE(u.years_experience, 0),
        NULLIF(TRIM(u.hidden_employer_name), '')
    INTO v_user_location, v_user_years, v_hidden_employer
    FROM users u
    WHERE u.id = p_user_id;

    RETURN QUERY
    WITH job_scores AS (
        SELECT
            j.id AS j_id,
            (
                LEAST(1.0::REAL, GREATEST(
                    0::REAL,
                    ((1 - (j.embedding <=> v_user_embedding)) - 0.55) / 0.20
                )) * 50
            )::REAL AS sem_score,
            -- IDF-weighted: SUM(idf of matched required) / SUM(idf of all
            -- required) * 25. Un-refreshed skills fall back to weight 1.0.
            (COALESCE(
                (SELECT COALESCE(SUM(COALESCE(idf.idf, 1.0)), 0)::REAL
                   FROM job_skills js_req
                   JOIN skills s_req ON s_req.id = js_req.skill_id
                   LEFT JOIN skill_idf idf ON idf.skill_id = js_req.skill_id
                  WHERE js_req.job_id = j.id
                    AND js_req.is_required = true
                    AND s_req.name = ANY(v_user_skills))
                / NULLIF(
                    (SELECT COALESCE(SUM(COALESCE(idf.idf, 1.0)), 0)::REAL
                       FROM job_skills js_tot
                       LEFT JOIN skill_idf idf ON idf.skill_id = js_tot.skill_id
                      WHERE js_tot.job_id = j.id
                        AND js_tot.is_required = true),
                    0
                )
                * 25,
                0
            ))::REAL AS sk_score,
            (
                public.compute_experience_score(
                    v_user_years,
                    j.experience_min_years,
                    j.experience_max_years
                ) * 10
            )::REAL AS exp_score,
            (
                CASE
                    WHEN NULLIF(LOWER(TRIM(COALESCE(v_user_location, ''))), '') IS NOT NULL
                         AND NULLIF(LOWER(TRIM(COALESCE(j.location, ''))), '') IS NOT NULL
                         AND (
                             POSITION(LOWER(TRIM(v_user_location)) IN LOWER(TRIM(j.location))) > 0
                             OR POSITION(LOWER(TRIM(j.location)) IN LOWER(TRIM(v_user_location))) > 0
                         )
                    THEN 10
                    WHEN LOWER(TRIM(COALESCE(j.work_arrangement, ''))) IN ('remote', 'hybrid')
                    THEN 10
                    ELSE 0
                END
            )::REAL AS loc_score,
            (
                GREATEST(
                    0::REAL,
                    (1.0 - LEAST(
                        EXTRACT(EPOCH FROM (NOW() - COALESCE(j.posted_at, j.created_at)))
                        / 86400.0 / 30.0,
                        1.0
                    )) * 5
                )
            )::REAL AS rec_score,
            ARRAY(
                SELECT s2.name::TEXT
                  FROM job_skills js2
                  JOIN skills s2 ON s2.id = js2.skill_id
                 WHERE js2.job_id = j.id
                   AND js2.is_required = true
                   AND s2.name = ANY(v_user_skills)
            )::TEXT[] AS m_skills,
            ARRAY(
                SELECT s2.name::TEXT
                  FROM job_skills js2
                  JOIN skills s2 ON s2.id = js2.skill_id
                 WHERE js2.job_id = j.id
                   AND js2.is_required = true
                   AND NOT (s2.name = ANY(v_user_skills))
            )::TEXT[] AS miss_skills
        FROM jobs j
        WHERE j.is_active = true
          AND COALESCE(j.is_review_required, false) = false
          AND j.embedding IS NOT NULL
          AND (j.closing_date IS NULL OR j.closing_date >= CURRENT_DATE)
          AND (
            v_hidden_employer IS NULL
            OR j.company IS NULL
            OR POSITION(LOWER(v_hidden_employer) IN LOWER(TRIM(j.company))) = 0
          )
    ),
    ranked AS (
        SELECT
            js.j_id,
            js.sem_score,
            js.sk_score,
            js.exp_score,
            js.loc_score,
            js.rec_score,
            (js.sem_score + js.sk_score + js.exp_score + js.loc_score + js.rec_score)::REAL AS f_score,
            js.m_skills,
            js.miss_skills
        FROM job_scores js
        WHERE (js.sem_score + js.sk_score + js.exp_score + js.loc_score + js.rec_score) >= 35
          AND js.sem_score >= 10
    )
    SELECT
        r.j_id,
        r.f_score,
        r.sem_score,
        r.sk_score,
        r.exp_score,
        r.loc_score,
        r.rec_score,
        r.m_skills,
        r.miss_skills,
        format(
            'Semantic %s/50, skills %s/25, experience %s/10, location %s/10, recency %s/5.',
            ROUND(r.sem_score::numeric, 1),
            ROUND(r.sk_score::numeric, 1),
            ROUND(r.exp_score::numeric, 1),
            ROUND(r.loc_score::numeric, 1),
            ROUND(r.rec_score::numeric, 1)
        )::TEXT,
        r.sem_score,
        r.sk_score,
        (r.loc_score + r.rec_score)::REAL,
        r.f_score
    FROM ranked r
    WHERE r.f_score >= p_min_score
    ORDER BY r.f_score DESC
    LIMIT p_limit;
END;
$$;

COMMENT ON FUNCTION public.match_jobs_for_user(uuid, real, integer) IS
    'Hybrid job match v7: calibrated semantic ramp ((sim-0.55)/0.20)*50 + 25 IDF-weighted skills (SUM idf matched / SUM idf required, rare skills weigh more; migration 181 skill_idf MV) + 10 exp + 10 location + 5 recency; requires sem_score >= 10; hard floor 35.';

GRANT EXECUTE ON FUNCTION public.match_jobs_for_user(uuid, real, integer)
    TO authenticated, service_role;

COMMIT;
