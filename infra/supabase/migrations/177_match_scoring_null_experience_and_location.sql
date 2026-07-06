-- 177: Match-quality fixes — stop rewarding no-signal jobs (NULL experience)
--      and stop missing real location matches (exact-equality bug).
--
-- CONTEXT (AUDIT_2026_07_06_MATCHING.md, findings F2 + F3)
-- --------------------------------------------------------
-- Symptom: irrelevant listings (e.g. "Consultancy Expert Database
-- Registration") reach the 50-point display threshold while genuinely
-- relevant local jobs rank below them.
--
-- Root causes fixed here:
--
-- 1. NULL experience treated as a PERFECT fit (F2).
--    compute_experience_score(user, NULL, NULL) returned 1.0, so a job with
--    NO experience data — the classic low-quality scraped/notice listing —
--    collected the full 15 experience points, while a real job that states
--    "5 years required" scores as low as 7.5 for a junior user. No-signal
--    beat real-signal. New behaviour: both-NULL returns a NEUTRAL 0.75
--    (11.25/15). Jobs that state requirements the user satisfies still get
--    the full 15, so well-specified relevant jobs now out-rank vague ones.
--
-- 2. Location scored by exact string equality only (F3).
--    'lusaka' vs 'lusaka, zambia' / 'lusaka province' scored 0, while any
--    remote/hybrid job got the full 10. Real local jobs were penalised
--    relative to remote junk. New behaviour: case-insensitive bidirectional
--    containment (user location inside job location or vice versa) awards
--    the 10 points. Known accepted looseness: a user location of "Zambia"
--    matches any job whose location ends in ", Zambia" — country-level users
--    genuinely accept any Zambian location, so this is acceptable.
--
-- Everything else from migration 166 is preserved VERBATIM:
--   * calibrated semantic ramp ((sim - 0.55) / 0.20) * 50
--   * weights 20 skills / 15 experience / 10 location / 5 recency
--   * hard floor 35 and p_min_score filter
--   * hidden-employer substring filter on jobs.company
--   * exclusion of inactive / review-required / expired / no-embedding jobs
--   * RPC signature and RETURNS TABLE shape incl. legacy aliases
--   * pinned search_path (090 hardening) — re-declared inside CREATE since
--     DROP + CREATE discards ALTER FUNCTION settings.
--
-- Score-shift impact (worst case): a job with no experience data loses
-- 3.75 points. A no-signal fresh remote listing drops from 30 to 26.25
-- "free" points; genuinely matching local jobs gain up to +10 location
-- points they were previously denied. Net effect: relevant jobs move UP
-- the ranking relative to vague listings.
--
-- ROLLBACK: re-apply the 166 match_jobs_for_user body and the 060
-- compute_experience_score body in a new higher-numbered migration
-- (see ROLLBACK_NOTES.md).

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
                * 20,
                0
            ))::REAL AS sk_score,
            (
                public.compute_experience_score(
                    v_user_years,
                    j.experience_min_years,
                    j.experience_max_years
                ) * 15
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
            'Semantic %s/50, skills %s/20, experience %s/15, location %s/10, recency %s/5.',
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
    'Hybrid job match v5: calibrated semantic ramp ((sim-0.55)/0.20)*50 + 20 skills + 15 exp (neutral 0.75 when job states none) + 10 location (containment match) + 5 recency; hard floor 35; excludes hidden_employer_name substring matches on job.company.';

COMMIT;
