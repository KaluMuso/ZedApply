-- 180: skills canonicalization review — dismissals + suggestion RPC.
--
-- Backs the admin "Skills" review queue (app/api/v1/admin_skills.py):
--   * skill_review_dismissals — candidates an admin explicitly kept as
--     their own canonical ("Create new" in the UI). Dismissed rows stop
--     appearing in the review queue; skills.merged_at stays NULL.
--   * skill_review_queue(...)  — pg_trgm-powered duplicate suggestions:
--     for each unmerged, undismissed skill, the most trigram-similar
--     other unmerged skill above the threshold, plus how many
--     job_skills + user_skills rows reference the candidate.
--
-- pg_trgm + vector are already installed (see migration 024). The
-- backend falls back to Python-side embedding cosine when this RPC is
-- missing (e.g. migration not yet applied), so deploys are order-safe.
--
-- Idempotent: IF NOT EXISTS / CREATE OR REPLACE throughout.

BEGIN;

CREATE TABLE IF NOT EXISTS skill_review_dismissals (
    skill_id UUID PRIMARY KEY REFERENCES skills(id) ON DELETE CASCADE,
    dismissed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE skill_review_dismissals IS
  'Skills an admin dismissed from the canonicalization review queue '
  '("keep as its own canonical"). Backend service role only — no RLS, '
  'mirroring analytics_events (migration 024).';

-- ── RPC: skill_review_queue ────────────────────────────────────────
-- One row per candidate that has a close-enough trigram neighbour.
-- Candidates: unmerged (canonical_of IS NULL, merged_at IS NULL) and
-- not dismissed. Suggestions: any OTHER unmerged skill; tie-break on
-- shorter name (matches match_skill_trgm in migration 024).
CREATE OR REPLACE FUNCTION skill_review_queue(
    max_rows INTEGER DEFAULT 20,
    sim_threshold REAL DEFAULT 0.45
) RETURNS TABLE(
    candidate_id UUID,
    candidate_name TEXT,
    suggested_id UUID,
    suggested_name TEXT,
    similarity REAL,
    occurrences BIGINT
)
LANGUAGE sql STABLE
SET search_path = public, pg_catalog
AS $$
    WITH candidates AS (
        SELECT s.id, s.name
        FROM skills s
        WHERE s.canonical_of IS NULL
          AND s.merged_at IS NULL
          AND NOT EXISTS (
              SELECT 1 FROM skill_review_dismissals d WHERE d.skill_id = s.id
          )
        ORDER BY s.created_at DESC NULLS LAST
        LIMIT GREATEST(max_rows, 1) * 10
    )
    SELECT c.id,
           c.name::TEXT,
           t.id,
           t.name::TEXT,
           t.sim,
           (SELECT count(*) FROM job_skills js WHERE js.skill_id = c.id)
         + (SELECT count(*) FROM user_skills us WHERE us.skill_id = c.id)
    FROM candidates c
    CROSS JOIN LATERAL (
        SELECT s2.id, s2.name, similarity(s2.name, c.name)::REAL AS sim
        FROM skills s2
        WHERE s2.id <> c.id
          AND s2.canonical_of IS NULL
          AND s2.merged_at IS NULL
          AND similarity(s2.name, c.name) >= sim_threshold
        ORDER BY similarity(s2.name, c.name) DESC, char_length(s2.name) ASC
        LIMIT 1
    ) t
    ORDER BY t.sim DESC
    LIMIT GREATEST(max_rows, 1);
$$;

COMMIT;
