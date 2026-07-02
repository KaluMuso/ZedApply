BEGIN;
ALTER TABLE public.tender_ingestion_runs
  ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMPTZ;
UPDATE public.tender_ingestion_runs
  SET heartbeat_at = started_at
  WHERE heartbeat_at IS NULL;
CREATE INDEX IF NOT EXISTS tender_ingestion_runs_running_idx
  ON public.tender_ingestion_runs (status, heartbeat_at)
  WHERE status = 'running';
COMMIT;
