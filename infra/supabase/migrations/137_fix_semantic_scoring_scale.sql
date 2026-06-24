<<<<<<<< HEAD:infra/supabase/migrations/136_restore_anisotropy_semantic_scoring.sql
-- 136_restore_anisotropy_semantic_scoring.sql
========
-- 137: Fix semantic scoring scale to handle embedding anisotropy
--
-- NOTE: Originally committed as 061_fix_semantic_scoring_scale.sql, which
-- collided with the already-applied 061_match_batches.sql. A duplicate version
-- prefix is silently skipped by `supabase db push` (the 061 version is already
-- recorded in schema_migrations), so the fix never reached prod. Renumbered to
-- a free sequential slot (137; 136 is taken by the tenders card-fields RPC fix).
-- The body is order-safe: it only does CREATE OR REPLACE FUNCTION on
-- match_jobs_for_user, which migration 060 created.
>>>>>>>> origin/master:infra/supabase/migrations/137_fix_semantic_scoring_scale.sql
--
-- PURPOSE (audit AUDIT_2026_06_24.md, finding C1)
-- ----------------------------------------------
-- Restore the embedding-anisotropy penalty on the semantic component of
-- match_jobs_for_user. The fix shipped as 061_fix_semantic_scoring_scale.sql
-- (POWER(similarity, 5) * 50) was DEAD ON ARRIVAL because:
--
--   * 071_match_jobs_hidden_employer.sql redefines the function with LINEAR
--     scoring ((1 - distance) * 50) and sorts AFTER 061, so on a fresh apply
--     071 overwrites 061.
--   * Production's migration ledger is already past 061, so a newly-added 061
--     file is never re-applied to prod either.
--
-- Net effect: generic-embedding anisotropy (~0.75 cosine baseline for unrelated
-- docs) produced ~37.5 semantic points, clearing the hard floor of 35 and
-- polluting match feeds / WhatsApp + email digests.
--
-- THIS MIGRATION is a NEW, highest-numbered file so it both wins on a fresh
-- apply (runs after 071) and reaches production (runs after 135).
--
-- INVARIANT NOTE (AGENTS.md sec.2): this changes the *semantic* term only.
-- It PRESERVES verbatim from 071:
--   * the hidden-employer substring filter on jobs.company
--   * the full RETURNS TABLE shape incl. legacy aliases
--     (vector_score, skill_score, bonus_score, final_score)
--   * weights 20 skills / 15 experience / 10 location / 5 recency
--   * the hard floor of 35 and the p_min_score filter
--   * the RPC signature (p_user_id, p_min_score, p_limit)
--
-- search_path: 090_function_search_path_immutable.sql pinned search_path on the
-- 071-defined function via ALTER. DROP + CREATE drops that setting, so we re-pin
-- it inside the CREATE (SET search_path = public, pg_catalog).
--
-- Semantic scoring math (v3):
--   semantic = POWER(GREATEST(0, 1 - cosine_distance), 5) * 50
--   sim 0.75 -> ~11.8   sim 0.85 -> ~23.1   sim 0.95 -> ~38.6
--
-- ROLLBACK: re-apply the 071 body (linear semantic) in a new higher-numbered
-- migration. See infra/supabase/migrations/ROLLBACK_NOTES.md.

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
            -- v3 semantic: POWER(similarity, 5) penalizes the high baseline
            -- cosine similarity of anisotropic embedding models so unrelated
            -- jobs do not inherit ~37.5 baseline points.
            (
                POWER(
                    GREATEST(0::REAL, (1 - (j.embedding <=> v_user_embedding))),
                    5
                ) * 50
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
                    WHEN v_user_location IS NOT NULL
                         AND j.location IS NOT NULL
                         AND LOWER(TRIM(v_user_location)) = LOWER(TRIM(j.location))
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

COMMENT ON FUNCTION public.match_jobs_for_user(UUID, REAL, INTEGER) IS
    'Hybrid job match v3: POWER(semantic,5)*50 + 20 skills + 15 exp + 10 loc + 5 recency; '
    'hard floor 35; excludes hidden_employer_name substring matches on job.company.';

COMMIT;
