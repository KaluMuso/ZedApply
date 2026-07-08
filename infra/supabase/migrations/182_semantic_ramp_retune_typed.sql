-- 182: Retune the semantic ramp for typed (RETRIEVAL_DOCUMENT/QUERY) embeddings.
--
-- Migration 178 calibrated the ramp ((sim-0.55)/0.20)*50 to the UNTYPED
-- embedding distribution (measured p50 0.575, p99 0.665, max 0.754). The #10
-- structured re-embed (2026-07-08, STRUCTURED_EMBEDDING_INPUT on) shifted the
-- CV×job similarity distribution up and tightened it:
--     typed p50 0.608, p75 0.631, p90 0.649, p95 0.662, p99 0.684, max 0.738.
-- Under the old ramp on typed embeddings, the median pair scores ~14.5/50 and
-- the sem_score>=10 gate (old sim>=0.59) admits ~90% of all pairs — inflated
-- scores and a useless gate.
--
-- Retune floor 0.55 -> 0.60, width 0.20 -> 0.12 (ceiling 0.72): non-match
-- median pairs now score ~3/50, p90 ~20, p99 ~35, and the sem_score>=10 gate
-- becomes sim >= 0.624 (~top 28% of pairs) — selective again. Everything else,
-- including the IDF-weighted skills block from 181, is verbatim.
--
-- ROLLBACK: re-apply the 181 body (ramp -0.55)/0.20) in a higher-numbered
-- migration. If STRUCTURED_EMBEDDING_INPUT is turned back off (untyped
-- re-embed), also revert this ramp — it is calibrated to typed embeddings.

BEGIN;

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
            -- Ramp retuned for typed embeddings: floor 0.60, width 0.12.
            (
                LEAST(1.0::REAL, GREATEST(
                    0::REAL,
                    ((1 - (j.embedding <=> v_user_embedding)) - 0.60) / 0.12
                )) * 50
            )::REAL AS sem_score,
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
    'Hybrid job match v8: semantic ramp retuned for typed embeddings ((sim-0.60)/0.12)*50 + 25 IDF-weighted skills (181) + 10 exp + 10 location + 5 recency; sem_score>=10 gate = sim>=0.624; hard floor 35.';

GRANT EXECUTE ON FUNCTION public.match_jobs_for_user(uuid, real, integer)
    TO authenticated, service_role;

COMMIT;
