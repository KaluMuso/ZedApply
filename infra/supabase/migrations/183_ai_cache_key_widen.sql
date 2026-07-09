-- 183: widen ai_cache.cache_key so the batch-extract LLM cache stops overflowing.
--
-- Batch cache keys are "batch_extract:{feature}:{model}:{64-char sha256}",
-- which is always well over 64 chars. Every insert into ai_cache from the
-- batch LLM stack (tender extraction, scrape enrichment) therefore failed with
-- Postgres 22001 "value too long for type character varying(64)", so the cache
-- never populated and every unchanged page/PDF re-billed the LLM. The column
-- is a hash-derived key with no meaningful length ceiling — widen it to TEXT.
-- Any unique index on cache_key is preserved across a varchar->text change.
ALTER TABLE public.ai_cache ALTER COLUMN cache_key TYPE text;
