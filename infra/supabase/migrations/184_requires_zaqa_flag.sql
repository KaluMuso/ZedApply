-- 184: flag jobs/tenders that require a ZAQA (Zambia Qualifications Authority)
-- certificate / qualification verification.
--
-- Many Zambian postings — especially for foreign-earned qualifications or
-- regulated professions — require candidates to hold a ZAQA verification
-- certificate. Surfacing this up front (a ribbon on the site + social cards)
-- saves seekers a wasted application. Detected at ingest from the posting text
-- (see app/services/zaqa.py) and/or the extraction LLM; default false.
ALTER TABLE public.jobs ADD COLUMN IF NOT EXISTS requires_zaqa boolean NOT NULL DEFAULT false;
ALTER TABLE public.tenders ADD COLUMN IF NOT EXISTS requires_zaqa boolean NOT NULL DEFAULT false;
