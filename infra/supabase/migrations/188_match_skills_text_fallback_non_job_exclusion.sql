-- 188: Skills-aware matching without job_skills + non-job exclusion.
--
-- Symptom (2026-11-28): matches driven by semantic similarity alone. Causes:
--   1. job_skills is only populated from scraper skills_required (usually empty)
--      and LLM enrichment, which silently returns nothing on OpenRouter 429 /
--      open circuit. Jobs with no (or one generic) job_skills row scored ~0 on
--      the 25-point skills component, or a full 25 on a single generic skill.
--   2. Training programmes ("Consulting 101: Free 3-Month Skills Programme")
--      were matched like vacancies.
--
-- Changes (weights unchanged: 50 sem / 25 skills / 10 exp / 10 loc / 5 rec):
--   * public.norm_skill_term(): text normaliser shared with Python
--     (services/job_skill_text_fallback.py).
--   * public.is_non_job_title(): course/training/webinar/scholarship detector
--     (mirrors services/non_job_listing.py). Internship/apprenticeship/
--     industrial_attachment employment types are never excluded.
--   * Skills component: ratio = GREATEST(job_skills ratio, text ratio).
--       - generic skills (microsoft office, communication...) no longer count
--         toward the numerator.
--       - job_skills ratio now uses denominator GREATEST(total_idf, 3.0) so a
--         single generic job skill can no longer yield a full score.
--       - text ratio = distinct user skills (name or alias, generic terms
--         excluded) found as whole phrases in title + requirements +
--         description, saturating at 5; weighted x0.6 when the job already has
--         >= 3 job_skills rows, x1.0 otherwise.
--     matched_skills includes text-derived matches.
-- Everything else is verbatim from 182.
-- ROLLBACK: re-apply the 182 body in a higher-numbered migration, then drop
-- public.is_non_job_title(text, text) and public.norm_skill_term(text).

BEGIN;

CREATE OR REPLACE FUNCTION public.norm_skill_term(p_text TEXT)
RETURNS TEXT LANGUAGE sql IMMUTABLE
  SET search_path = public, pg_catalog
AS $$
    SELECT btrim(regexp_replace(lower(COALESCE(p_text, '')), '[^a-z0-9+#]+', ' ', 'g'));
$$;

CREATE OR REPLACE FUNCTION public.is_non_job_title(p_title TEXT, p_employment_type TEXT DEFAULT NULL)
RETURNS BOOLEAN LANGUAGE sql IMMUTABLE
  SET search_path = public, pg_catalog
AS $$
    SELECT CASE
        WHEN lower(COALESCE(p_employment_type, '')) IN ('internship', 'apprenticeship', 'industrial_attachment')
            THEN false
        ELSE COALESCE(p_title, '') ~* '(^|[^a-z])(free\s+(\d+[\s-]*(month|week|day)s?\s+)?(online\s+)?(skills?\s+)?(programme|program|course|training|workshop|webinar|bootcamp)|(skills?|training|learning|online|short|certificate|certification)\s+(programme|program|course)s?|webinar|masterclass|bootcamp|workshop|scholarship|bursary|fellowship\s+programme|enrol(l)?ment\s+open|course\s+registration|open\s+day)([^a-z]|$)'
    END;
$$;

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
    -- Normalised generic/soft terms never counted in text overlap
    -- (mirror of GENERIC_SKILL_TERMS in job_skill_text_fallback.py).
    v_generic        TEXT[] := ARRAY[
        'communication','communication skills','teamwork','team player','leadership',
        'management','microsoft office','ms office','microsoft word','ms word',
        'computer literacy','problem solving','time management','interpersonal skills',
        'organisational skills','organizational skills','attention to detail',
        'english','driving','customer service','hard working','flexibility'
    ];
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
    WITH us_terms AS (
        SELECT
            s.name::TEXT AS skill_name,
            ARRAY(
                SELECT DISTINCT public.norm_skill_term(t0)
                  FROM unnest(
                           ARRAY[s.name::TEXT]
                           || COALESCE((SELECT array_agg(a.alias::TEXT)
                                          FROM skill_aliases a
                                         WHERE a.skill_id = s.id), ARRAY[]::TEXT[])
                       ) AS t0
                 WHERE length(public.norm_skill_term(t0)) >= 3
                   AND NOT (public.norm_skill_term(t0) = ANY(v_generic))
            ) AS terms
        FROM user_skills us
        JOIN skills s ON s.id = us.skill_id
        WHERE us.user_id = p_user_id
    ),
    job_scores AS (
        SELECT
            j.id AS j_id,
            -- Ramp retuned for typed embeddings: floor 0.60, width 0.12.
            (
                LEAST(1.0::REAL, GREATEST(
                    0::REAL,
                    ((1 - (j.embedding <=> v_user_embedding)) - 0.60) / 0.12
                )) * 50
            )::REAL AS sem_score,
            (
                GREATEST(
                    COALESCE(
                        (SELECT COALESCE(SUM(COALESCE(idf.idf, 1.0)), 0)::REAL
                           FROM job_skills js_req
                           JOIN skills s_req ON s_req.id = js_req.skill_id
                           LEFT JOIN skill_idf idf ON idf.skill_id = js_req.skill_id
                          WHERE js_req.job_id = j.id
                            AND js_req.is_required = true
                            AND NOT (public.norm_skill_term(s_req.name) = ANY(v_generic))
                            AND s_req.name = ANY(v_user_skills))
                        / GREATEST(
                            (SELECT COALESCE(SUM(COALESCE(idf.idf, 1.0)), 0)::REAL
                               FROM job_skills js_tot
                               LEFT JOIN skill_idf idf ON idf.skill_id = js_tot.skill_id
                              WHERE js_tot.job_id = j.id
                                AND js_tot.is_required = true),
                            3.0::REAL
                          ),
                        0
                    ),
                    LEAST(1.0, cardinality(tm.names) / 5.0)
                    * CASE
                        WHEN (SELECT COUNT(*) FROM job_skills jc
                               WHERE jc.job_id = j.id AND jc.is_required = true) >= 3
                        THEN 0.6 ELSE 1.0
                      END
                ) * 25
            )::REAL AS sk_score,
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
                SELECT DISTINCT x FROM unnest(
                    ARRAY(
                        SELECT s2.name::TEXT
                          FROM job_skills js2
                          JOIN skills s2 ON s2.id = js2.skill_id
                         WHERE js2.job_id = j.id
                           AND js2.is_required = true
                           AND s2.name = ANY(v_user_skills)
                    ) || tm.names
                ) AS x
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
        CROSS JOIN LATERAL (
            SELECT ' ' || public.norm_skill_term(
                       COALESCE(j.title, '') || ' . '
                       || COALESCE(array_to_string(j.requirements, ' . '), '') || ' . '
                       || LEFT(COALESCE(j.description, ''), 6000)
                   ) || ' ' AS txt
        ) jt
        CROSS JOIN LATERAL (
            SELECT ARRAY(
                SELECT ut.skill_name
                  FROM us_terms ut
                 WHERE EXISTS (
                         SELECT 1 FROM unnest(ut.terms) t
                          WHERE POSITION(' ' || t || ' ' IN jt.txt) > 0)
            )::TEXT[] AS names
        ) tm
        WHERE j.is_active = true
          AND NOT public.is_non_job_title(j.title, j.employment_type::TEXT)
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
    'Hybrid job match v9: semantic ramp ((sim-0.60)/0.12)*50 + 25 skills (IDF job_skills ratio shrunk for sparse jobs, GREATEST with title/requirements/description text overlap vs user skills+aliases); non-job listings excluded (188) + 10 exp + 10 location + 5 recency; sem_score>=10 gate = sim>=0.624; hard floor 35.';

GRANT EXECUTE ON FUNCTION public.match_jobs_for_user(uuid, real, integer)
    TO authenticated, service_role;

COMMIT;
