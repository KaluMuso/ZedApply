CREATE TABLE public.tender_ingestion_runs (
    id uuid DEFAULT uuid_generate_v4() PRIMARY KEY,
    status text NOT NULL DEFAULT 'running',
    started_at timestamptz DEFAULT now(),
    finished_at timestamptz,
    sources_queued int,
    tenders_inserted int DEFAULT 0,
    tenders_updated int DEFAULT 0,
    errors_count int DEFAULT 0
);

ALTER TABLE public.tender_ingestion_runs ENABLE ROW LEVEL SECURITY;
