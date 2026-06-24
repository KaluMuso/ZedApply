-- Ledger backfill for migrations 136–138 (2026-06-24).
--
-- Context: prod applies numbered migrations manually and records them in
-- supabase_migrations.schema_migrations as (synthetic timestamp version,
-- NNN_name). After the matching/tenders fixes shipped, the live functions were
-- already in their final state in prod:
--   * match_jobs_for_user  -> POWER(5) semantic + hidden_employer filter +
--                             search_path=public,pg_catalog (verified via
--                             pg_get_functiondef)
--   * match_tenders        -> returns the card fields category/province/
--                             closing_date/requirements/source_url (verified
--                             via pg_get_function_result)
-- but the ledger had no rows for 136/137/138.
--
-- These rows register them as applied so the registry matches on-disk
-- filenames. IMPORTANT: 137's on-disk body is the 060-era definition WITHOUT
-- the hidden_employer filter / search_path; it is intentionally superseded by
-- 138. Recording both here prevents a future `supabase db push` from re-running
-- 137 alone and re-introducing the hidden-employer privacy regression.
--
-- Idempotent. Run once in the Supabase SQL Editor (service_role).
-- Verify:
--   SELECT version, name FROM supabase_migrations.schema_migrations
--    WHERE name LIKE '13%' ORDER BY version;

INSERT INTO supabase_migrations.schema_migrations (version, name, statements)
SELECT * FROM (VALUES
  ('20260624190001', '136_match_tenders_return_card_fields',
    ARRAY['-- already applied in prod: match_tenders returns card fields']::text[]),
  ('20260624190002', '137_fix_semantic_scoring_scale',
    ARRAY['-- superseded by 138; recorded so db push will not re-run the 060-era body']::text[]),
  ('20260624190003', '138_match_jobs_power_semantic_with_hidden_employer',
    ARRAY['-- already applied in prod: POWER(5)+hidden_employer+search_path']::text[])
) AS t(version, name, statements)
WHERE NOT EXISTS (
  SELECT 1 FROM supabase_migrations.schema_migrations sm WHERE sm.name = t.name
);
