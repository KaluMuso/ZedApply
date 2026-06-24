-- Migration: 136_match_tenders_return_card_fields.sql
-- Description: Extend the match_tenders RPC return shape so the /tenders/matches
--   endpoint surfaces the fields the frontend match cards actually render.
--
-- Bug being fixed:
--   migration 122 created match_tenders() returning only
--   (tender_id, procuring_entity, title, similarity, final_score).
--   GET /api/v1/tenders/matches returns those RPC rows verbatim, but the
--   frontend match card (apps/frontend/src/app/tenders/matches/
--   TendersMatchesPageClient.tsx) reads tender.category, tender.province,
--   tender.closing_date, tender.requirements and tender.source_url.
--   Because those keys were absent at runtime, every match card rendered
--   "Closes Invalid Date" (new Date(undefined)) with empty category/province
--   badges. This adds the missing columns to the RPC output.
--
--   The change is additive — existing columns keep their names/positions and
--   five columns are appended — so no current consumer breaks.
--
-- match_tenders RETURNS TABLE so the return type changes; CREATE OR REPLACE
-- cannot alter the OUT columns of an existing function, hence the DROP first.

BEGIN;

DROP FUNCTION IF EXISTS public.match_tenders(VECTOR(768), FLOAT, INT, TEXT[], TEXT[]);

CREATE OR REPLACE FUNCTION public.match_tenders (
  p_query_embedding VECTOR(768),
  p_match_threshold FLOAT,
  p_match_count INT,
  p_industry_tags TEXT[],
  p_provinces TEXT[]
)
RETURNS TABLE (
  tender_id UUID,
  procuring_entity TEXT,
  title TEXT,
  similarity REAL,
  final_score REAL,
  category TEXT,
  province TEXT,
  closing_date TIMESTAMPTZ,
  requirements TEXT,
  source_url TEXT
)
LANGUAGE plpgsql STABLE AS $$
BEGIN
  RETURN QUERY
  WITH raw_matches AS (
    SELECT
      t.id AS t_id,
      t.procuring_entity AS t_procuring_entity,
      t.title AS t_title,
      (1 - (te.embedding <=> p_query_embedding))::REAL AS sim,
      (
        ((1 - (te.embedding <=> p_query_embedding)) * 40) + -- Semantic Weight (40%)
        (CASE WHEN t.category = ANY(p_industry_tags) THEN 30.0 ELSE 0.0 END) + -- Category Alignment (30%)
        (CASE WHEN t.province = ANY(p_provinces) OR t.province = 'National' THEN 20.0 ELSE 0.0 END) + -- Geographic Match (20%)
        (GREATEST(0.0, (1.0 - EXTRACT(EPOCH FROM (NOW() - t.created_at)) / (86400.0 * 30.0))) * 10.0) -- Deadline Urgency / Recency (10%)
      )::REAL AS score,
      t.category AS t_category,
      t.province AS t_province,
      t.closing_date AS t_closing_date,
      t.requirements AS t_requirements,
      t.source_url AS t_source_url
    FROM public.tenders t
    JOIN public.tender_embeddings te ON t.id = te.tender_id
    WHERE t.is_active = true
      AND (t.closing_date IS NULL OR t.closing_date >= CURRENT_DATE)
  ),
  deduplicated AS (
    SELECT DISTINCT ON (rm.t_id)
      rm.t_id,
      rm.t_procuring_entity,
      rm.t_title,
      rm.sim,
      rm.score,
      rm.t_category,
      rm.t_province,
      rm.t_closing_date,
      rm.t_requirements,
      rm.t_source_url
    FROM raw_matches rm
    WHERE rm.sim > p_match_threshold
    ORDER BY rm.t_id, rm.sim DESC
  )
  SELECT
    d.t_id,
    d.t_procuring_entity,
    d.t_title,
    d.sim,
    d.score,
    d.t_category,
    d.t_province,
    d.t_closing_date,
    d.t_requirements,
    d.t_source_url
  FROM deduplicated d
  ORDER BY d.score DESC
  LIMIT p_match_count;
END;
$$;

COMMENT ON FUNCTION public.match_tenders(VECTOR(768), FLOAT, INT, TEXT[], TEXT[]) IS
    'Hybrid tender matching: 40% semantic + 30% category + 20% geography + 10% recency. Returns card-render fields (category, province, closing_date, requirements, source_url) consumed by /tenders/matches.';

-- Grant execution to API consumers
GRANT EXECUTE ON FUNCTION public.match_tenders(VECTOR(768), FLOAT, INT, TEXT[], TEXT[])
    TO authenticated, anon, service_role;

COMMIT;
