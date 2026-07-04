-- 172: Per-run status tracking for admin force-scrapes of scrape_targets.
-- Force scrape used to run synchronously inside the HTTP request (Playwright
-- fallback ~50s -> gateway timeouts with no trace). Runs now execute in the
-- background and the admin UI polls this table (mirrors tender_ingestion_runs,
-- migrations 133/160). Depends on 121_scrape_targets.

BEGIN;

CREATE TABLE IF NOT EXISTS public.scrape_target_runs (
    id            UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    target_id     UUID NOT NULL REFERENCES scrape_targets(id) ON DELETE CASCADE,
    target_type   TEXT NOT NULL DEFAULT 'jobs',
    status        TEXT NOT NULL DEFAULT 'running'
        CHECK (status IN ('running', 'complete', 'failed')),
    items_found   INTEGER NOT NULL DEFAULT 0,
    new_inserted  INTEGER NOT NULL DEFAULT 0,
    error         TEXT,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    heartbeat_at  TIMESTAMPTZ,
    finished_at   TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_scrape_target_runs_target
    ON scrape_target_runs (target_id, started_at DESC);

COMMENT ON TABLE scrape_target_runs IS
    'Background force-scrape runs for scrape_targets (admin UI polls status).';

ALTER TABLE public.scrape_target_runs ENABLE ROW LEVEL SECURITY;

COMMIT;
