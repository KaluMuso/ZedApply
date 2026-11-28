-- 191: per-target scrape health on scrape_targets.
-- Before this, a target whose fetch failed (e.g. Jina 422, dead host) looked
-- identical to one with no open vacancies. The hourly n8n trigger and the admin
-- UI can now see last_status / last_error / consecutive_failures per target.
ALTER TABLE public.scrape_targets
    ADD COLUMN IF NOT EXISTS last_status TEXT
        CHECK (last_status IS NULL OR last_status IN ('ok', 'error')),
    ADD COLUMN IF NOT EXISTS last_error TEXT,
    ADD COLUMN IF NOT EXISTS last_error_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS last_success_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS consecutive_failures INTEGER NOT NULL DEFAULT 0;
