-- 178: Match-quality retune — reweight skills vs experience and gate on
--      minimum semantic relevance (audit F4/F5 follow-up, measured on prod).
--
-- MEASURED EVIDENCE (2026-07-06, 199 stored matches, 12 users)
-- ------------------------------------------------------------
-- Score histogram: 165/199 (83%) of matches sat in the 50-60 band; only 2
-- scored 70+. Component averages per band:
--            sem/50  skills/20  exp/15  loc/10  rec/5
--   50-60:   30.1       2.8      14.8     2.7    4.0   <- junk band
--   70+  :   34.0      18.0      15.0     0.0    4.4   <- real matches
--
-- Read: SKILLS OVERLAP is the discriminator (18.0 vs 2.8). Experience
-- (15.0 vs 14.8) and recency (4.4 vs 4.0) are near-constants — free points
-- that separate nothing. Semantic barely separates (34 vs 30) inside its
-- compressed 0.55-0.69 band. Zero dismiss/apply labels exist yet, so a
-- fitted reweight is impossible; this is the structural fix the audit
-- recommended, sized from the component data above.
--
-- Changes vs 177 (everything else verbatim):
--   * skills weight   20 -> 25  (discriminating signal gets the transfer)
--   * experience wt   15 -> 10  (non-discriminating; still neutral-0.75 for
--                                no-data jobs per 177, i.e. 7.5/10)
--   * semantic gate: ranked rows additionally require sem_score >= 10
--     (similarity >= 0.59) so nothing can surface on ancillary points alone
--
-- Projected effect on the measured bands: junk 50-60 band re-scores to
-- ~47.8-50.3 (falls at/below the 50 display threshold); the 70+ band is
-- unchanged (~70.9). Weights still sum to 100.
--
-- ROLLBACK: re-apply the 177 match_jobs_for_user body in a new
-- higher-numbered migration (see ROLLBACK_NOTES.md).

BEGIN;

-- ── 1. compute_experience_score: neutral prior for no-data jobs ──────────

CREATE OR REPLACE FUNCTION public.compute_experience_score(
    p_user_years INTEGER,
    p_job_min_years INTEGER,
    p_job_max_years INTEGER DEFAULT NULL
)
RETURNS REAL
LANGUAGE sql
IMMUTABLE
SET search_path = public, pg_catalog
AS $$
    SELECT CASE
        -- Job states no experience requirement at all: neutral prior
        -- (0.75), NOT a perfect fit. No-signal must not outrank signal.
        WHEN p_job_min_years IS NULL AND p_job_max_years IS NULL THEN 0.75::REAL
        WHEN p_job_max_years IS NOT NULL
             AND COALESCE(p_user_years, 0) > p_job_max_years THEN
            GREATEST(
                0.5::REAL,
                (1.0 - 0.1 * (COALESCE(p_user_years, 0) - p_job_max_years))::REAL
            )
        WHEN p_job_min_years IS NOT NULL
             AND COALESCE(p_user_years, 0) < p_job_min_years THEN
            GREATEST(
                0.5::REAL,
                (1.0 - 0.1 * (p_job_min_years - COALESCE(p_user_years, 0)))::REAL
            )
        ELSE 1.0::REAL
    END;
$$;

COMMENT ON FUNCTION public.compute_experience_score(INTEGER, INTEGER, INTEGER) IS
    'Experience-fit multiplier for match scoring: 1.0 when stated requirements are met, [0.5,1.0) penalty band when not, 0.75 neutral when the job states no requirements (migration 177).';

GRANT EXECUTE ON FUNCTION public.compute_experience_score(INTEGER, INTEGER, INTEGER)
    TO authenticated, service_role;

-- ── 2. match_jobs_for_user v5: containment-based location match ──────────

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
            (COALESCE(
                (SELECT COUNT(*)::REAL
                   FROM job_skills js_req
                   JOIN skills s_req ON s_req.id = js_req.skill_id
                  WHERE js_req.job_id = j.id
                    AND js_req.is_required = true
                    AND s_req.name = ANY(v_user_skills))
                / NULLIF(
                    (SELECT COUNT(*)::REAL
                       FROM job_skills js_tot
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
    'Hybrid job match v6: calibrated semantic ramp ((sim-0.55)/0.20)*50 + 25 skills + 10 exp (neutral 0.75 when job states none) + 10 location (containment) + 5 recency; requires sem_score >= 10 (sim >= 0.59) so nothing surfaces on ancillary points alone; hard floor 35; hidden-employer filter unchanged.';

COMMIT;
