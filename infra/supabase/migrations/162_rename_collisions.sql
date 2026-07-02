-- P0.1 / P1 rename decisions for migration prefix collisions (MIGRATION_LEDGER_AUDIT.md §3).
-- Comments only — no DDL. Physical renames are applied in step 3 of PR U.
--
-- Rule: one canonical file per numeric prefix; duplicates move to the next unused
-- prefix (163–165). Prod ledger rows are authoritative for which file stayed.

-- ---------------------------------------------------------------------------
-- 063 — repo collision (§3a): two distinct files, same prefix
-- ---------------------------------------------------------------------------
-- Canonical: 063_seed_legal_docs.sql
--   Seeds legal_docs with ZDPA policy text (SAFE, idempotent INSERT ON CONFLICT).
-- Duplicate → 163_trusted_devices_and_sensitive_actions.sql
--   trusted_devices table + users.otp_channel_preference (applied OOB; RISKY
--   unconditional UPDATE). Renamed 2026-07-02 per MIGRATION_LEDGER_AUDIT.md.

-- ---------------------------------------------------------------------------
-- 074 — repo collision (§3a)
-- ---------------------------------------------------------------------------
-- Canonical: 074_cv_generations_match_link.sql
--   Prod ledger recorded this name (version 20260528000002).
-- Duplicate → 164_billing_email_log.sql
--   billing_email_log table. Never recorded under prefix 074 in prod.
--   Renamed 2026-07-02 per MIGRATION_LEDGER_AUDIT.md.

-- ---------------------------------------------------------------------------
-- 107 — ledger collision (§3b); single repo file, no rename needed
-- ---------------------------------------------------------------------------
-- Canonical repo file: 107_dedupe_key_trigger_insert_only.sql
--   Never applied to prod under this name.
-- Prod ledger has three dashboard iterations instead:
--   107_rls_reference_tables_read, 107_public_read_rls_policies,
--   107_rls_public_read_reference_tables (§5). Leave historical ledger rows.

-- ---------------------------------------------------------------------------
-- 108 — ledger collision (§3b); single repo file, no rename needed
-- ---------------------------------------------------------------------------
-- Canonical repo file: 108_rls_audit_gap_tables.sql
--   Never applied to prod under this name.
-- Prod ledger has 108_bwana_event_log (×2) plus a bare version=108 row (§3b).
-- Repo file stays at prefix 108; ledger orphans documented in §5 / 161.

-- ---------------------------------------------------------------------------
-- 122 — repo collision (§3a)
-- ---------------------------------------------------------------------------
-- Canonical: 122_add_tenders_and_business_profiles.sql
--   Prod ledger recorded this name (version 20260613174934).
-- Duplicate → 165_admin_scraper_upgrades.sql
--   scrape_targets.target_type column (ADD COLUMN without IF NOT EXISTS).
--   Renamed 2026-07-02 per MIGRATION_LEDGER_AUDIT.md. IF NOT EXISTS fix deferred to PR V.
