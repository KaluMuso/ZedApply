-- Weekly GSC indexation snapshots for trend monitoring (admin / n8n cron).

CREATE TABLE IF NOT EXISTS seo_gsc_snapshots (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    captured_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    site_url        TEXT NOT NULL,
    configured      BOOLEAN NOT NULL DEFAULT FALSE,
    impressions     INTEGER,
    clicks          INTEGER,
    ctr             DOUBLE PRECISION,
    position        DOUBLE PRECISION,
    indexed_pages   INTEGER,
    sitemap_urls    INTEGER,
    orphan_count    INTEGER NOT NULL DEFAULT 0,
    sitemap_stats   JSONB NOT NULL DEFAULT '[]'::jsonb,
    orphan_paths    JSONB NOT NULL DEFAULT '[]'::jsonb,
    coverage        JSONB NOT NULL DEFAULT '{}'::jsonb,
    errors          JSONB NOT NULL DEFAULT '[]'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_seo_gsc_snapshots_captured_at
    ON seo_gsc_snapshots (captured_at DESC);

ALTER TABLE seo_gsc_snapshots ENABLE ROW LEVEL SECURITY;

-- Service role only — no anon/authenticated policies.
COMMENT ON TABLE seo_gsc_snapshots IS
    'Google Search Console indexation audit snapshots (admin cron).';
