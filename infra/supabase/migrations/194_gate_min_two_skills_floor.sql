-- 194: match_jobs_for_user v12 - gate floor of 2 shared skills + sparse-job fix.
-- (a) BUG: a job with ONE listed skill scored the full 40/40 skills points. The
--     job_skills ratio was IDF-weighted with denominator GREATEST(SUM(idf), 3.0);
--     idf = ln((1+N)/(1+df))+1 is ~5-6 for a rare skill, so the "min 3" floor was
--     compared with an IDF sum, never applied: 1 shared of 1 listed = 5.8/5.8 = 1.0.
--     Fix: pad jobs with < 3 listed skills to 3 slots at the job's mean IDF, i.e.
--     denominator = SUM(idf) * GREATEST(n,3)/n. 1 shared of 1 => <= 1/3 of the ratio.
--     Text-overlap branch unchanged (saturates at 5 matches; x0.6 if job lists >= 3).
-- (b) OWNER DECISION: gate = >= 3 shared OR (>= 2 shared AND >= 30% of the job's
--     non-generic listed skills). One shared skill never passes.
-- ROLLBACK: re-run 193 (see ROLLBACK_NOTES.md).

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
    final_score       REAL,
    skills_matched_count INTEGER,
    job_skills_total     INTEGER
) LANGUAGE plpgsql STABLE
  SET search_path = public, pg_catalog
AS $$
DECLARE
    v_user_embedding VECTOR(768);
    v_user_skills    TEXT[];
    v_user_location  TEXT;
    v_user_years     INTEGER;
    v_hidden_employer TEXT;
    v_term_skill     TEXT[];
    v_term_pad       TEXT[];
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
    SELECT c.embedding INTO v_user_embedding FROM cvs c
    WHERE c.user_id = p_user_id AND c.is_primary = true LIMIT 1;

    IF v_user_embedding IS NULL THEN
        RAISE EXCEPTION 'User has no primary CV with embedding';
    END IF;

    SELECT COALESCE(ARRAY_AGG(s.name), ARRAY[]::TEXT[]) INTO v_user_skills
    FROM user_skills us JOIN skills s ON s.id = us.skill_id
    WHERE us.user_id = p_user_id;

    SELECT u.location::TEXT, COALESCE(u.years_experience, 0),
           NULLIF(TRIM(u.hidden_employer_name), '')
      INTO v_user_location, v_user_years, v_hidden_employer
      FROM users u WHERE u.id = p_user_id;

    -- User skill/alias terms, normalised once (193). One row per (skill, term).
    SELECT COALESCE(ARRAY_AGG(x.skill_name), ARRAY[]::TEXT[]),
           COALESCE(ARRAY_AGG(' ' || x.term || ' '), ARRAY[]::TEXT[])
      INTO v_term_skill, v_term_pad
      FROM (
        SELECT DISTINCT n.skill_name, n.term
          FROM (
            SELECT s.name::TEXT AS skill_name,
                   public.norm_skill_term(t0) AS term
              FROM user_skills us
              JOIN skills s ON s.id = us.skill_id
              CROSS JOIN LATERAL unnest(
                  ARRAY[s.name::TEXT]
                  || COALESCE((SELECT array_agg(a.alias::TEXT)
                                 FROM skill_aliases a
                                WHERE a.skill_id = s.id), ARRAY[]::TEXT[])
              ) AS t0
             WHERE us.user_id = p_user_id
          ) n
         WHERE length(n.term) >= 3
           AND NOT (n.term = ANY(v_generic))
         ORDER BY n.term, n.skill_name
         LIMIT 400
      ) x;

    RETURN QUERY
    WITH cand AS MATERIALIZED (
            SELECT q.c_id, q.c_sem
        FROM (
            SELECT
                j.id AS c_id,
                (LEAST(1.0::REAL, GREATEST(
                    0::REAL,
                    ((1 - (j.embedding <=> v_user_embedding)) - 0.60) / 0.12
                )) * 35)::REAL AS c_sem
            FROM jobs j
            WHERE j.is_active = true
              AND j.embedding IS NOT NULL
              AND COALESCE(j.is_review_required, false) = false
              AND (j.closing_date IS NULL OR j.closing_date >= CURRENT_DATE)
              AND (
                v_hidden_employer IS NULL
                OR j.company IS NULL
                OR POSITION(LOWER(v_hidden_employer) IN LOWER(TRIM(j.company))) = 0
              )
              AND NOT public.is_non_job_title(j.title, j.employment_type::TEXT)
        ) q
        WHERE q.c_sem >= 7  -- sim >= 0.624; cheap filters + sem gate before text overlap
    ),
    -- Text overlap (193): job text normalised once, strpos per term, survivors only.
    tmatch AS MATERIALIZED (
        SELECT j.id AS t_id, cd.c_sem AS t_sem, tm.names AS t_names
        FROM cand cd
        JOIN jobs j ON j.id = cd.c_id
        CROSS JOIN LATERAL (
            SELECT ' ' || public.norm_skill_term(
                       COALESCE(j.title, '') || ' . '
                       || COALESCE(array_to_string(j.requirements, ' . '), '') || ' . '
                       || LEFT(COALESCE(j.description, ''), 6000)
                   ) || ' ' AS txt
             OFFSET 0  -- fence: compute txt once, not once per term
        ) jt
        CROSS JOIN LATERAL (
            SELECT ARRAY(
                SELECT DISTINCT tt.skill_name
                  FROM unnest(v_term_skill, v_term_pad) AS tt(skill_name, pad)
                 WHERE strpos(jt.txt, tt.pad) > 0
            )::TEXT[] AS names
        ) tm
    ),
    -- Gate inputs: shared = DISTINCT union of job_skills + text matches (no generics);
    -- total = non-generic required job_skills.
    sh AS MATERIALIZED (
        SELECT t.t_id, t.t_sem, t.t_names, jm.shared, jm.total
        FROM tmatch t
        CROSS JOIN LATERAL (
            SELECT
                ARRAY(
                    SELECT DISTINCT x
                      FROM unnest(
                               ARRAY(
                                   SELECT s3.name::TEXT
                                     FROM job_skills js3
                                     JOIN skills s3 ON s3.id = js3.skill_id
                                    WHERE js3.job_id = t.t_id
                                      AND js3.is_required = true
                                      AND s3.name = ANY(v_user_skills)
                               ) || t.t_names
                           ) AS x
                     WHERE NOT (public.norm_skill_term(x) = ANY(v_generic))
                )::TEXT[] AS shared,
                (SELECT COUNT(DISTINCT js4.skill_id)::INTEGER
                   FROM job_skills js4
                   JOIN skills s4 ON s4.id = js4.skill_id
                  WHERE js4.job_id = t.t_id
                    AND js4.is_required = true
                    AND NOT (public.norm_skill_term(s4.name) = ANY(v_generic))
                ) AS total
        ) jm
    ),
    job_scores AS MATERIALIZED (
        SELECT
            j.id AS j_id,
            sh.t_sem AS sem_score,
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
                        / NULLIF(
                            -- 194: pad to >= 3 slots at the job's mean IDF
                            (SELECT SUM(COALESCE(idf.idf, 1.0))::REAL
                                    * GREATEST(COUNT(*), 3)::REAL / NULLIF(COUNT(*), 0)::REAL
                               FROM job_skills js_tot
                               LEFT JOIN skill_idf idf ON idf.skill_id = js_tot.skill_id
                              WHERE js_tot.job_id = j.id
                                AND js_tot.is_required = true),
                            0::REAL
                          ),
                        0
                    ),
                    LEAST(1.0, cardinality(sh.t_names) / 5.0)
                    * CASE
                        WHEN (SELECT COUNT(*) FROM job_skills jc
                               WHERE jc.job_id = j.id AND jc.is_required = true) >= 3
                        THEN 0.6 ELSE 1.0
                      END
                ) * 40
            )::REAL AS sk_score,
            (public.compute_experience_score(
                v_user_years, j.experience_min_years, j.experience_max_years
            ) * 10)::REAL AS exp_score,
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
            GREATEST(0::REAL, (1.0 - LEAST(
                EXTRACT(EPOCH FROM (NOW() - COALESCE(j.posted_at, j.created_at)))
                / 86400.0 / 30.0, 1.0)) * 5)::REAL AS rec_score,
            ARRAY(
                SELECT DISTINCT x FROM unnest(
                    ARRAY(
                        SELECT s2.name::TEXT
                          FROM job_skills js2
                          JOIN skills s2 ON s2.id = js2.skill_id
                         WHERE js2.job_id = j.id
                           AND js2.is_required = true
                           AND s2.name = ANY(v_user_skills)
                    ) || sh.t_names
                ) AS x
            )::TEXT[] AS m_skills,
            ARRAY(
                SELECT s2.name::TEXT
                  FROM job_skills js2
                  JOIN skills s2 ON s2.id = js2.skill_id
                 WHERE js2.job_id = j.id
                   AND js2.is_required = true
                   AND NOT (s2.name = ANY(v_user_skills))
            )::TEXT[] AS miss_skills,
            cardinality(sh.shared)::INTEGER AS shared_cnt,
            NULLIF(sh.total, 0)::INTEGER AS skills_total
        FROM sh
        JOIN jobs j ON j.id = sh.t_id
        -- Owner rule (194): >= 3 shared skills OR (>= 2 shared AND >= 30% of the
        -- job's listed skills). A single shared skill never passes.
        WHERE (
            cardinality(sh.shared) >= 3
            OR (
                cardinality(sh.shared) >= 2
                AND sh.total > 0
                AND cardinality(sh.shared)::NUMERIC >= 0.30 * sh.total
            )
        )
    ),
    ranked AS (
        SELECT
            js.j_id, js.sem_score, js.sk_score, js.exp_score, js.loc_score, js.rec_score,
            (js.sem_score + js.sk_score + js.exp_score + js.loc_score + js.rec_score)::REAL AS f_score,
            js.m_skills, js.miss_skills, js.shared_cnt, js.skills_total
        FROM job_scores js
        WHERE (js.sem_score + js.sk_score + js.exp_score + js.loc_score + js.rec_score) >= 35
          AND js.sem_score >= 7
    )
    SELECT
        r.j_id, r.f_score, r.sem_score, r.sk_score, r.exp_score, r.loc_score, r.rec_score,
        r.m_skills, r.miss_skills,
        format(
            'Semantic %s/35, skills %s/40, experience %s/10, location %s/10, recency %s/5.',
            ROUND(r.sem_score::numeric, 1), ROUND(r.sk_score::numeric, 1),
            ROUND(r.exp_score::numeric, 1), ROUND(r.loc_score::numeric, 1),
            ROUND(r.rec_score::numeric, 1)
        )::TEXT,
        r.sem_score, r.sk_score, (r.loc_score + r.rec_score)::REAL, r.f_score,
        r.shared_cnt, r.skills_total
    FROM ranked r
    WHERE r.f_score >= p_min_score
    ORDER BY r.f_score DESC
    LIMIT p_limit;
END;
$$;

COMMENT ON FUNCTION public.match_jobs_for_user(uuid, real, integer) IS
    'Hybrid job match v12 (194): skill gate (>=3 shared skills OR (>=2 shared AND >=30% of non-generic listed skills)); sparse-job skills ratio padded to 3 slots; v11 (193) perf structure kept; 35 sem / 40 skills / 10 exp / 10 loc / 5 recency, sem gate sim>=0.624, floor 35, non-job exclusion; user terms are normalised once and text overlap runs only on candidates that pass the cheap filters and the semantic gate.';

GRANT EXECUTE ON FUNCTION public.match_jobs_for_user(uuid, real, integer)
    TO authenticated, service_role;

COMMIT;
