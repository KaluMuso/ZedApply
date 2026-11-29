# Production Migration Ledger Audit — ZedApply

**Repo:** `KaluMuso/ZedApply` @ `master` (audited commit `80bd7d51`)
**Supabase project:** `<SUPABASE_PROJECT_REF>` (ZedApply, eu-west-2, ACTIVE_HEALTHY)
**Date:** 2026-07-02
**Scope:** Read-only. No SQL other than `SELECT` was run against Supabase; no repo files were renamed or modified; no code was changed. This document is the only artifact.

## How this audit was produced

- The live ledger and `information_schema` were read with `SELECT`-only queries against the production project.
- All 154 `.sql` files under `infra/supabase/migrations/` (plus `ROLLBACK_NOTES.md`) were fetched from the repo. Each file's bytes were verified byte-for-byte against its Git blob SHA (`git hash-object`), so the SHA256 fingerprints below are computed over the exact committed bytes — **154/154 verified**.
- Column references in application code were checked with GitHub code search across `apps/backend/app`.

> **SHA256 note:** the "SHA256(12)" column is the first 12 hex chars of `sha256sum` over the exact committed file bytes (git-blob-verified). It is intended as a stable fingerprint for future collision detection.

---

## 1. Live ledger snapshot

`SELECT version, name FROM supabase_migrations.schema_migrations ORDER BY version;` — **96 rows**. Production head is `20260624190003` = **`138_match_jobs_power_semantic_with_hidden_employer`**.

| version | name |
|---|---|
| 108 | *(null)* |
| 109 | *(null)* |
| 20260419111928 | create_core_tables |
| 20260419112002 | create_functions_triggers_rls |
| 20260501111541 | create_cv_generations_table |
| 20260510111053 | 009_fix_match_rpc_type_mismatch |
| 20260510112023 | 009_fix_match_rpc_type_mismatch_v2 |
| 20260510112451 | 009_fix_match_rpc_type_mismatch_v3 |
| 20260510221940 | 008_relax_payment_method_check |
| 20260510221948 | 010_admin_stats_and_tier_constraints |
| 20260510223251 | 011_widen_ai_cache_type_check |
| 20260512163415 | 012_cv_upload_queue |
| 20260512214008 | 013_drop_widened_check_constraints |
| 20260517092013 | 025_canonicalize_skill_refs |
| 20260517130000 | 026_user_preferences |
| 20260517130100 | 027_admin_jobs_audit |
| 20260517130200 | 029_jobs_review_match_crediting_auto_match |
| 20260517130300 | 030_create_saved_jobs |
| 20260517130400 | 031_saved_jobs_rls |
| 20260517130500 | 032_experience_profile_enrichment |
| 20260517130600 | 033_subscription_billing_periods |
| 20260517130700 | 034_experience_penalty_0_1 |
| 20260517130800 | 035_activate_subscription_rpc |
| 20260517130900 | 036_drop_subscription_match_counters |
| 20260517131000 | 037_tier_config |
| 20260517131100 | 038_whatsapp_job_ingest_columns |
| 20260517131200 | 039_apply_source_tracking |
| 20260517131300 | 040_rls_policies_track1 |
| 20260517131400 | 041_job_review_queue |
| 20260517131500 | 042_match_jobs_review_required_filter |
| 20260517131600 | 043_jobs_contact_phone |
| 20260517131700 | 044_schema_guard_rls_rpc |
| 20260517131800 | 045_ai_cache_classifier_metadata |
| 20260517131900 | 046_jobs_deep_scrape_enrichment |
| 20260517132000 | 047_create_skills_dictionary |
| 20260517132100 | 048_match_jobs_60_30_10_scoring |
| 20260517132200 | 049_user_dashboard_preferences |
| 20260517132300 | 050_user_notifications |
| 20260517132400 | 051_generated_documents_dashboard_index |
| 20260517132500 | 052_subscription_tier_gating |
| 20260517132600 | 053_restore_canonical_tier_model |
| 20260517132700 | 054_tier_config_check_recovery |
| 20260517132800 | 055_free_tier_promo |
| 20260517132900 | 056_canonical_skills_parent_notes |
| 20260517133000 | 057_interview_prep |
| 20260517133100 | 059_audit_idempotent |
| 20260517133200 | 060_match_jobs_v2_weighted |
| 20260517133300 | 061_match_batches |
| 20260517133400 | 062_dual_channel_notifications |
| 20260524000001 | 066_hnsw_and_pruning |
| 20260524000002 | 067_job_expiration_cron |
| 20260527000001 | 069_user_referrals |
| 20260527000002 | 070_user_settings_extensions |
| 20260527000003 | 071_match_jobs_hidden_employer |
| 20260527000004 | 072_consent_log |
| 20260528000001 | 073_job_quality_sections |
| 20260528000002 | 074_cv_generations_match_link |
| 20260528000003 | 075_application_status |
| 20260528000004 | 076_employer_portal |
| 20260528000005 | 077_cover_letter_versions |
| 20260528000006 | 078_cvs_pdf_path |
| 20260528000007 | 079_web_push_subscriptions |
| 20260528000008 | 080_apply_url_backfill_log |
| 20260530082054 | welcome_email_sent |
| 20260530082107 | migration_ledger_backfill |
| 20260530124844 | 083_schema_guard_columns_rpc |
| 20260530125013 | 084_prod_schema_guard_alignment |
| 20260530204535 | security_invoker_views |
| 20260601054319 | 088_employer_portal_rls_policies |
| 20260601092107 | 089_lock_down_schema_guard_columns_rpc |
| 20260601092319 | 090_function_search_path_immutable |
| 20260603081919 | 099_admin_stats_job_review_counts |
| 20260603100001 | 091_cv_generations_rls_scope_down |
| 20260603100002 | 092_bwana_platform_config |
| 20260603100003 | 093_bwana_escalation_log |
| 20260603100004 | 094_admin_notifications_schema |
| 20260603100005 | 095_jobs_user_facing_view |
| 20260603100006 | 096_employer_portal_extensions |
| 20260603100007 | 097_match_dismiss_fields |
| 20260603100008 | 098_user_notifications_table |
| 20260603990001 | 099_match_dismiss_note |
| 20260604000001 | 100_in_app_notifications |
| 20260604010001 | 101_admin_broadcast_notifications |
| 20260604020001 | 102_admin_stats_jobs_active_public |
| 20260604030001 | 103_zambia_skill_aliases_fix |
| 20260604040001 | 104_user_notifications_retention |
| 20260604050001 | 105_referral_paid_status |
| 20260604060001 | 106_notifications_train_schema_guard |
| 20260604205316 | 102_jobs_dedupe_key_unique |
| 20260605000001 | 107_rls_reference_tables_read |
| 20260605000002 | 108_bwana_event_log |
| 20260605082004 | 107_public_read_rls_policies |
| 20260607092458 | 107_rls_public_read_reference_tables |
| 20260607092607 | 095_jobs_user_facing_view_v2 |
| 20260607120507 | 108_bwana_event_log |
| 20260607120512 | 109_reconcile_migration_ledger_gaps |
| 20260610012903 | 111_tier_billing_period_and_annual_rows |
| 20260610012920 | 112_entitlements_and_boosters |
| 20260613174934 | 122_add_tenders_and_business_profiles |
| 20260624190001 | 136_match_tenders_return_card_fields |
| 20260624190002 | 137_fix_semantic_scoring_scale |
| 20260624190003 | 138_match_jobs_power_semantic_with_hidden_employer |

**Immediate observations**

- The **version scheme differs between repo and ledger.** Repo files are numbered `NNN_name.sql`; the ledger stores **timestamp** versions (`20260…`) plus two bare integer versions (`108`, `109`). There is no mechanical mapping between the two, which is the root enabler of every drift below.
- Migrations `009`, `095`, `099`, `102`, `107`, `108`, `109` each appear **more than once** in the ledger (see §3).
- The ledger jumps `122 → 136`, yet the corresponding schema for `123–135` **is present in the live database** (see §5/§6) — those migrations were applied out-of-band and never recorded.

---

## 2. Repo migration inventory

All files under `infra/supabase/migrations/`, grouped by prefix number. `Cls` = SAFE / RISKY / UNKNOWN (re-application safety, defined in §4). Rows where a prefix appears more than once are **collisions** (§3).

| Prefix | File | First line / description | SHA256(12) | Cls |
|---|---|---|---|---|
| 001 | 001_initial_schema.sql | -- Zed CV — Initial Database Schema | e4aa92593d5a | RISKY |
| 002 | 002_admin_and_preferences.sql | -- 002 — Admin role + notification preferences | 81106f335dc6 | SAFE |
| 003 | 003_frontend_overhaul_and_tiers.sql | -- 003 — Tier rename + performance/indexes + profile/application tables | 85ed06e389e1 | RISKY |
| 004 | 004_cv_generations_and_admin_views.sql | -- 004 — CV generations table + cv_analysis cache type | 4693b33e31e1 | SAFE |
| 005 | 005_super_standard_tier_and_interview_prep.sql | -- 005 — Super Standard tier (K500/mo) + interview prep cache type | 3ef9fccfed3f | RISKY |
| 006 | 006_email_notifications_and_tier_limits.sql | -- 006 — email_notifications_enabled preference + tier-limit refresh | c6f28589b42a | RISKY |
| 007 | 007_align_embedding_dim_to_768.sql | Reconcile the migration source with the live production schema | c80a18099c06 | RISKY |
| 008 | 008_relax_payment_method_check.sql | The original payments.payment_method CHECK constraint | f68725bde907 | SAFE |
| 009 | 009_fix_match_rpc_type_mismatch.sql | Fix a return-type mismatch in match_jobs_for_user() | 669171dfc4ab | SAFE |
| 010 | 010_admin_stats_and_tier_constraints.sql | Two fixes that should have shipped in earlier migrations | f30e17fe6be8 | SAFE |
| 011 | 011_widen_ai_cache_type_check.sql | The ai_cache.cache_type CHECK constraint (from 001) | 5dd7c9e7d1e0 | SAFE |
| 012 | 012_cv_upload_queue.sql | -- 012: cv_upload_queue | 5253e990ad5b | SAFE |
| 013 | 013_drop_widened_check_constraints.sql | Migration 011's own comment named this slice as next | 08a7d05f7237 | RISKY |
| 014 | 014_filter_expired_from_matching.sql | The match_jobs_for_user() RPC defined in 009 | 2c0ddc470beb | RISKY |
| 015 | 015_cv_structured_sections.sql | Task #59 extends the LLM CV parser | 6efb110d1fb5 | SAFE |
| 016 | 016_jobs_richer_schema.sql | Task #60 parallels task #59 (CV sections) for the job side | bf4aeb7d81a5 | SAFE |
| 017 | 017_otp_codes_now_hashed.sql | Task #76: otp_codes.code now holds HMAC-SHA256 | 09755707c76b | SAFE |
| 018 | 018_data_subject_rights.sql | -- 018 — Data-subject rights groundwork | 44fcb06a2152 | RISKY |
| 019 | 019_user_consent.sql | -- 019 — users.consent_accepted_at | b54f7f6f8fb4 | RISKY |
| 020 | 020_legal_docs.sql | -- 020 — legal_docs table for admin-editable legal pages | 6c1caf9768a6 | SAFE |
| 021 | 021_widen_otp_code_for_hash.sql | HOTFIX for production 500 on /auth/otp/request | d42c677772bc | RISKY |
| 022 | 022_add_word_count_to_cv_generations.sql | HOTFIX (2026-05-15) — OTP code width family | 1ed441f67d34 | SAFE |
| 023 | 023_backfill_dropped_skills.sql | Recovers skills silently dropped by pre-fix upsert | 52f982f8dd5f | SAFE |
| 024 | 024_skills_embedding_and_canonical.sql | Phase 2 Initiative #1 — Semantic skill matching | 6ea68321cf0d | SAFE |
| 025 | 025_canonicalize_skill_refs.sql | Phase 2 Initiative #1 — canonical_of normalization | f2c8ffababd5 | SAFE |
| 026 | 026_user_preferences.sql | Phase 2 Initiative #4 — CV Generator data capture | 5380c14ec64a | SAFE |
| 027 | 027_admin_jobs_audit.sql | Adds an audit column tracking last admin edit | b9a0e9c7cef5 | SAFE |
| 029 | 029_jobs_review_match_crediting_auto_match.sql | Track 4b: review queue, match crediting, auto-match | f5962bee1fce | SAFE |
| 030 | 030_create_saved_jobs.sql | -- 030 — Create saved_jobs for DBs that never had it | 14e0ee44c2b2 | SAFE |
| 031 | 031_saved_jobs_rls.sql | -- 031 — RLS for public.saved_jobs (requires 030) | e44c9a149c40 | SAFE |
| 032 | 032_experience_profile_enrichment.sql | Track 4a-extend | c40b87fd2f50 | SAFE |
| 033 | 033_subscription_billing_periods.sql | Billing-period tracking for ZedApply subscriptions | b6a3b4050b8f | RISKY |
| 034 | 034_experience_penalty_0_1.sql | Track 4a-extend (follow-up): experience-gap penalty | 4cfdf96659b4 | SAFE |
| 035 | 035_activate_subscription_rpc.sql | Postgres RPC for paid subscription activation | 205850d24ae4 | SAFE |
| 036 | 036_drop_subscription_match_counters.sql | Match quota derived from matches.credited_at | 3311212ad473 | RISKY |
| 037 | 037_tier_config.sql | Editable tier pricing and match quotas | 1395f688549a | SAFE |
| 038 | 038_whatsapp_job_ingest_columns.sql | WhatsApp channel scraper: OCR audit trail + dedup | 051dc03d1628 | RISKY |
| 039 | 039_apply_source_tracking.sql | Track how apply links were resolved | 102eb8c2bf4e | SAFE |
| 040 | 040_rls_policies_track1.sql | -- 040 — Track 1: RLS for 10 unprotected tables | dfc539f95c4b | SAFE |
| 041 | 041_job_review_queue.sql | -- 041: Track 4e — review queue flags | 43f73cb7d75f | SAFE |
| 042 | 042_match_jobs_review_required_filter.sql | -- 042: Exclude is_review_required jobs from RPC | d47432875921 | SAFE |
| 043 | 043_jobs_contact_phone.sql | -- 043: contact_phone on jobs + export RPC | ba689438c475 | SAFE |
| 044 | 044_schema_guard_rls_rpc.sql | -- 044: RPC for production_readiness_audit.py | 39b475648e21 | SAFE |
| 045 | 045_ai_cache_classifier_metadata.sql | -- 045_ai_cache_classifier_metadata.sql | 4292c9f18e4e | SAFE |
| 046 | 046_jobs_deep_scrape_enrichment.sql | -- 046: Deep-scrape enrichment columns on jobs | f61d70608120 | SAFE |
| 047 | 047_create_skills_dictionary.sql | -- 047_create_skills_dictionary.sql | a999e0a14ede | SAFE |
| 048 | 048_match_jobs_60_30_10_scoring.sql | -- 048: Transparent 60/30/10 hybrid matching | 0e62de7e357f | SAFE |
| 049 | 049_user_dashboard_preferences.sql | -- 049 — Dashboard user settings on users | b750e3e7c6f2 | SAFE |
| 050 | 050_user_notifications.sql | -- 050: Track WhatsApp job digests per user | 7a69afaf7055 | SAFE |
| 051 | 051_generated_documents_dashboard_index.sql | -- generated_documents created in 001 | 61774f33366a | SAFE |
| 052 | 052_subscription_tier_gating.sql | -- 052_subscription_tier_gating.sql | 24dce74311b4 | RISKY |
| 053 | 053_restore_canonical_tier_model.sql | -- 053_restore_canonical_tier_model.sql | f5627268254b | RISKY |
| 054 | 054_tier_config_check_recovery.sql | -- 054_tier_config_check_recovery.sql | 9de2a2bc4afa | RISKY |
| 055 | 055_free_tier_promo.sql | -- 055_free_tier_promo.sql | e69a266802bf | RISKY |
| 056 | 056_canonical_skills_parent_notes.sql | -- 056_canonical_skills_parent_notes.sql | 72b2587f7b68 | SAFE |
| 057 | 057_interview_prep.sql | -- 060 — Bwana Interview: mock sessions, aptitude | 1cca47440c72 | SAFE |
| 059 | 059_audit_idempotent.sql | -- 059_audit_idempotent.sql | 8c8ffda22369 | SAFE |
| 060 | 060_match_jobs_v2_weighted.sql | -- 060: Weighted v2 hybrid matching (50/20/15/10/5) | a0025dc3d247 | SAFE |
| 061 | 061_match_batches.sql | -- 061: Nightly batch match runs | 0e411e92ef10 | SAFE |
| 062 | 062_dual_channel_notifications.sql | -- 062: Dual-channel notification preference | 1fe12be52d61 | RISKY |
| **063** | 063_seed_legal_docs.sql | -- 063 — Seed legal_docs with ZDPA policies | ae07ec9b3057 | SAFE |
| **063** | 063_trusted_devices_and_sensitive_actions.sql | -- 063: Trusted devices + OTP channel preference | ee44db7f7f2f | RISKY |
| 065 | 065_llm_usage_log.sql | -- LLM / embedding inference cost tracking (4F) | df21ff9a347b | SAFE |
| 066 | 066_hnsw_and_pruning.sql | -- 066_hnsw_and_pruning.sql | 75355b99493b | SAFE |
| 067 | 067_job_expiration_cron.sql | -- 067_job_expiration_cron.sql | 1e80b810b42f | RISKY |
| 068 | 068_admin_contact_and_sources.sql | -- 068: Multi-source provenance, force-publish | ae672eb2b0ed | RISKY |
| 069 | 069_user_referrals.sql | -- 069: Referral codes + attribution | e41928a20304 | SAFE |
| 070 | 070_user_settings_extensions.sql | -- 070: Dashboard settings extensions | 8ae8bf557ff1 | SAFE |
| 071 | 071_match_jobs_hidden_employer.sql | -- 071: Exclude current employer in RPC | 0650366bd663 | SAFE |
| 072 | 072_consent_log.sql | -- 072 — Consent audit log | 08a50550f22e | SAFE |
| 073 | 073_job_quality_sections.sql | -- Job ingest quality pipeline | 1e49a42dddfb | SAFE |
| **074** | 074_billing_email_log.sql | -- 074: Idempotent billing email sends | 2cfd86bb8715 | SAFE |
| **074** | 074_cv_generations_match_link.sql | -- 074 — Link cv_generations to a match | 954be750bf92 | SAFE |
| 075 | 075_application_status.sql | -- 075 — Application tracking on saved_jobs | da2caffd4adf | SAFE |
| 076 | 076_employer_portal.sql | -- 076: Employer portal — B2B candidate search | 855a893ae62c | SAFE |
| 077 | 077_cover_letter_versions.sql | -- 077 — Versioned cover letter edits | a781f6f82acc | SAFE |
| 078 | 078_cvs_pdf_path.sql | -- 078_cvs_pdf_path.sql | cc1c99e36534 | SAFE |
| 079 | 079_web_push_subscriptions.sql | -- 079: Web Push (VAPID) subscriptions | b8cbe58d7e3d | SAFE |
| 080 | 080_apply_url_backfill_log.sql | -- Audit log for apply_url backfill runs | 57c3c5faf32b | SAFE |
| 081 | 081_welcome_email_sent.sql | -- Track welcome email delivery | a545296fb1b4 | SAFE |
| 082 | 082_migration_ledger_backfill.sql | -- Backfill schema_migrations for 073–080 | 69ad0f390d66 | SAFE |
| 083 | 083_schema_guard_columns_rpc.sql | -- 083: RPC for ci_schema_guard.py live mode | 39162dc78442 | SAFE |
| 084 | 084_prod_schema_guard_alignment.sql | -- 084: Align prod columns missing on live DB | c1a0e869b3c6 | SAFE |
| 085 | 085_security_invoker_views.sql | -- Supabase advisor: security_definer_view fix | c8d5481e72eb | SAFE |
| 086 | 086_jobs_html_render.sql | -- WYSIWYG job descriptions + closure metadata | ca3f7098d0e7 | SAFE |
| 087 | 087_jobs_closure_view.sql | -- User-facing availability view | 4bbb52ad6fb6 | SAFE |
| 088 | 088_employer_rls_policies.sql | -- 088: RLS on employer tables | 9cd0b85da2b5 | SAFE |
| 089 | 089_lock_down_schema_guard_columns_rpc.sql | -- 089: Lock down schema_guard_columns RPC | 9fa02497131d | SAFE |
| 090 | 090_function_search_path_immutable.sql | -- 090: Pin search_path (advisor lint 0011) | 4f224401bf43 | SAFE |
| 091 | 091_cv_generations_rls_scope.sql | -- 091 — Scope cv_generations RLS to owner | d7dd2dcbf9d8 | SAFE |
| 092 | 092_bwana_platform_config.sql | -- 092: Admin-editable Bwana chatbot config | 8516e4ecc639 | UNKNOWN |
| 093 | 093_bwana_phase2_faq_analytics_tickets.sql | -- 093: Bwana phase 2 — FAQ intents, analytics | 3f94ff512ffc | SAFE |
| 094 | 094_bwana_user_escalation_email.sql | -- 094: Ack email when Bwana escalates | 619cfd80b8f0 | SAFE |
| 095 | 095_job_closure_lifecycle.sql | -- Job closure lifecycle: grey then hide | 616d88c85b8b | SAFE |
| 096 | 096_free_tier_promo_one_month.sql | -- Shorten free-tier welcome to 1 month | cea59abfb960 | SAFE |
| 097 | 097_match_dismiss_feedback.sql | -- 097: Optional not-interested reason | d6ce083cd638 | SAFE |
| 098 | 098_zambia_skill_aliases.sql | -- 098: Zambia job-market skill aliases | 2e681bc6bc98 | SAFE |
| 099 | 099_match_dismiss_note.sql | -- 099: Free-text note on hide-match | 9108ad1775c7 | SAFE |
| 100 | 100_in_app_notifications.sql | -- 100: In-app notification inbox | 30e66cb2d2d8 | SAFE |
| 101 | 101_admin_broadcast_notifications.sql | -- 101: Admin broadcast Web Push campaigns | 0bec5b7a5900 | SAFE |
| 102 | 102_admin_stats_jobs_active_public.sql | -- 102: admin_stats() + jobs_active_public | 43bd73938e41 | SAFE |
| 103 | 103_zambia_skill_aliases_fix.sql | -- 103: Repair 098 on NULL skill_id | a1eeef8782c7 | SAFE |
| 104 | 104_user_notifications_retention.sql | -- 104: Bounded retention for user_notifications | 254ad9f1b29c | SAFE |
| 105 | 105_referral_paid_status.sql | -- 105: Referral funnel status | 50e67866e585 | SAFE |
| 106 | 106_notifications_train_schema_guard.sql | -- 106: Idempotent schema guard (099–105) | 7f5d95848815 | SAFE |
| 107 | 107_dedupe_key_trigger_insert_only.sql | -- 107_dedupe_key_trigger_insert_only.sql | 747d6d4ff4b2 | SAFE |
| 108 | 108_rls_audit_gap_tables.sql | -- migration: 108_rls_audit_gap_tables | ac9591bd9463 | SAFE |
| 109 | 109_function_search_path_repin.sql | -- migration: 109_function_search_path_repin | 8ab9bb60e519 | SAFE |
| 110 | 110_belt_and_suspenders_backfill.sql | -- migration: 110_belt_and_suspenders_backfill | a4ac1978330c | RISKY |
| 111 | 111_tier_billing_period_and_annual_rows.sql | -- migration: 111_tier_billing_period_and_annual_rows | eccba201a7d2 | RISKY |
| 112 | 112_entitlements_and_boosters.sql | -- migration: 112_entitlements_and_boosters | 21b1377f25c6 | SAFE |
| 113 | 113_match_shares.sql | -- migration: 113_match_shares | 7e43d824e818 | SAFE |
| 118 | 118_drop_dead_jobs_columns.sql | -- PR G: Drop 8 columns that are 100% NULL | b4491549b4d9 | RISKY |
| 119 | 119_user_notifications_auto_match_channels.sql | -- 119: Expand user_notifications.channel CHECK | 9b429770c0f9 | SAFE |
| 120 | 120_add_faqs_and_tier_marketing.sql | -- Add marketing_blurb and is_highlighted | f21326492f02 | RISKY |
| 121 | 121_scrape_targets.sql | -- Migration: 121_scrape_targets.sql | f13d4be2a3fa | SAFE |
| **122** | 122_add_tenders_and_business_profiles.sql | -- Migration: 122_add_tenders_and_business_profiles.sql | 3c951feb4470 | SAFE |
| **122** | 122_admin_scraper_upgrades.sql | -- Migration: 122_admin_scraper_upgrades.sql | 0c679e21f8f7 | RISKY |
| 123 | 123_advanced_referral_growth.sql | -- migration: 113_advanced_referral_growth *(sic)* | b38c2ddfafad | SAFE |
| 124 | 124_tenders_expanded_fields.sql | -- Migration: 124_tenders_expanded_fields.sql | 83207658464a | SAFE |
| 125 | 125_tender_tier_config.sql | -- Migration: 125_tender_tier_config.sql | c729cc7d75fd | SAFE |
| 126 | 126_student_verification.sql | -- Migration: 126_student_verification.sql | 8c04dc2395a3 | SAFE |
| 127 | 127_companies_and_procurement_sources.sql | -- Migration: 127_companies_and_procurement_sources.sql | eadcefde832d | SAFE |
| 128 | 128_cv_template_preferences.sql | -- Migration: 128_cv_template_preferences.sql | a7dcc927953b | SAFE |
| 129 | 129_jobs_company_id_backfill.sql | -- Migration: 129_jobs_company_id_backfill.sql | 377afca7fdbc | SAFE |
| 130 | 130_tenders_bucket.sql | -- Migration: 130_tenders_bucket.sql | 754724b5a43b | SAFE |
| 131 | 131_tender_docs_bucket.sql | -- Migration 130: tender-docs storage bucket *(sic)* | bd4fadd23300 | SAFE |
| 132 | 132_admin_review_actions.sql | -- Add table for tracking admin review actions | 2b51cb3dc91a | SAFE |
| 133 | 133_tender_ingestion_runs.sql | CREATE TABLE public.tender_ingestion_runs ( | cd29daea4d04 | SAFE |
| 134 | 134_hotfix_add_company_id_to_views.sql | -- Hotfix: add company_id to jobs_user_facing | 321eb00b3a72 | SAFE |
| 135 | 135_add_enable_yearly_pricing.sql | -- 135: Add enable_yearly_pricing to platform config | 3f19e398808a | SAFE |
| 136 | 136_match_tenders_return_card_fields.sql | -- Migration: 136_match_tenders_return_card_fields.sql | abd9bc3c6f53 | SAFE |
| 137 | 137_fix_semantic_scoring_scale.sql | -- 137: Fix semantic scoring scale (anisotropy) | e17ec2694197 | SAFE |
| 138 | 138_match_jobs_power_semantic_with_hidden_employer.sql | -- 138: Restore hidden-employer filter + search_path | 6705f72dddbe | SAFE |
| 139 | 139_define_is_admin_and_review_policies.sql | -- 139_define_is_admin_and_review_policies.sql | f07b046c98d3 | SAFE |
| 140 | 140_add_jobs_dedupe_key.sql | -- 140_add_jobs_dedupe_key.sql | 5f0d2f6bbc1f | SAFE |
| 141 | 141_guard_expired_jobs_cron.sql | -- 141_guard_expired_jobs_cron.sql | 594c68f3cb5a | SAFE |
| 142 | 142_employer_job_posts.sql | -- F9: employer-portal job listings (pay-per-post) | 43c51e0e293d | SAFE |
| 143 | 143_company_logos_and_contact_quota.sql | -- Migration: 143_company_logos_and_contact_quota.sql | c697db6d6990 | SAFE |
| 146 | 146_credit_matches_atomic.sql | -- 146_credit_matches_atomic.sql | 6d87d3fc0efb | SAFE |
| 147 | 147_notification_failures.sql | -- 147_notification_failures.sql | ee1080ff2b82 | SAFE |
| 148 | 148_downgrade_subs_pgcron.sql | -- 148_downgrade_subs_pgcron.sql | c6e88a35d6b2 | SAFE |
| 149 | 149_growth_automation.sql | -- 139: Growth automation *(sic)* | ac9bc9437cd2 | SAFE |
| 150 | 150_employer_shortlist_credits.sql | -- F9b: pay-per-qualified-shortlist | ca688e302a36 | SAFE |
| 151 | 151_weekly_digest_channels.sql | -- 142: Weekly digest dedup channels *(sic)* | d5dd76afc197 | SAFE |
| 152 | 152_saved_searches.sql | -- 143: Persisted job search filters *(sic)* | b87d77ea587c | SAFE |
| 153 | 153_notification_queue.sql | -- 153_notification_queue.sql | 457e3f6f0888 | SAFE |
| 154 | 154_seo_gsc_snapshots.sql | -- Weekly GSC indexation snapshots | 4fb31c0a9c8c | SAFE |
| 155 | 155_government_skills_pipeline.sql | -- 150: Government Skills & Apprenticeship Pipeline *(sic)* | d7b79da6fd7c | SAFE |
| 156 | 156_institutions_skills_pipeline.sql | -- Migration: 149_institutions_skills_pipeline.sql *(sic)* | 29607628031b | SAFE |
| 157 | 157_apprenticeship_placement_indexes.sql | -- Migration: 150_apprenticeship_placement_indexes.sql *(sic)* | a829a2c22e3b | SAFE |
| 158 | 158_universities_and_student_profile.sql | -- Migration: 158_universities_and_student_profile.sql | 4c640cc61ca5 | SAFE |
| 159 | 159_student_ids_storage_bucket.sql | -- Migration: 159_student_ids_storage_bucket.sql | 3191224550c4 | SAFE |
| 160 | 160_tender_ingestion_heartbeat.sql | BEGIN; ALTER TABLE tender_ingestion_runs ADD heartbeat_at | f591453c45c7 | SAFE |
| — | ROLLBACK_NOTES.md | # Migration Rollback Notes | 22d982c5b413 | UNKNOWN |

*(sic)* marks files whose in-file header comment cites a **different** migration number than the filename — a sign of copy-paste renumbering that makes header comments unreliable as identifiers.

Prefix gaps in the repo (no file): 028, 058, 064, 114–117, 144, 145. Duplicated prefixes: **063, 074, 122** (see §3).

---

## 3. Prefix collision table

### 3a. Repo collisions (same prefix, different files)

All three collisions are **two genuinely different files** (distinct SHA256), not accidental duplicates:

| Prefix | File | SHA256(12) | Class | What it does |
|---|---|---|---|---|
| **063** | 063_seed_legal_docs.sql | ae07ec9b3057 | SAFE | Seeds `legal_docs` (55 KB of policy text) |
| **063** | 063_trusted_devices_and_sensitive_actions.sql | ee44db7f7f2f | RISKY | Adds `trusted_devices`, `users.otp_channel_preference` (unconditional `UPDATE`) |
| **074** | 074_billing_email_log.sql | 2cfd86bb8715 | SAFE | Creates `billing_email_log` |
| **074** | 074_cv_generations_match_link.sql | 954be750bf92 | SAFE | Adds `cv_generations.match_id`, `.source` |
| **122** | 122_add_tenders_and_business_profiles.sql | 3c951feb4470 | SAFE | Creates `tenders`, `business_profiles` |
| **122** | 122_admin_scraper_upgrades.sql | 0c679e21f8f7 | RISKY | `ALTER TABLE … ADD COLUMN` **without** `IF NOT EXISTS` |

These match the collisions flagged in the repo's prior audit ("report #407"). Because the deploy tooling keys migrations by prefix, two files sharing `063`/`074`/`122` are ambiguous: only one of each pair can be recorded under that prefix. In prod the ledger recorded **`074_cv_generations_match_link`** and **`122_add_tenders_and_business_profiles`**; the other member of each pair was never recorded under its own identity.

### 3b. Live ledger collisions (same prefix recorded multiple times)

| Prefix | Recorded ledger rows (version → name) | Notes |
|---|---|---|
| **009** | `…111053`→009_fix_match_rpc_type_mismatch, `…112023`→…_v2, `…112451`→…_v3 | One repo file (`009_fix_match_rpc_type_mismatch`); prod ran three hotfix iterations, only the base name exists in the repo. |
| **095** | `…100005`→095_jobs_user_facing_view, `…092607`→095_jobs_user_facing_view_v2 | **Neither** matches the repo's `095_job_closure_lifecycle`. Applied out-of-band twice; `_v2` applied *after* the three `107`s. |
| **099** | `…081919`→099_admin_stats_job_review_counts, `…990001`→099_match_dismiss_note | Repo's `099` is `099_match_dismiss_note` only; `099_admin_stats_job_review_counts` has no repo file. |
| **102** | `…020001`→102_admin_stats_jobs_active_public, `…205316`→102_jobs_dedupe_key_unique | Repo's `102` is `102_admin_stats_jobs_active_public` only; `102_jobs_dedupe_key_unique` has no repo file. |
| **107** | `…000001`→107_rls_reference_tables_read, `…082004`→107_public_read_rls_policies, `…092458`→107_rls_public_read_reference_tables | **Three different files** under prefix 107, **none** the repo's `107_dedupe_key_trigger_insert_only`. All three are RLS "public read" variants — the same fix iterated three times directly in prod. |
| **108** | `108`*(bare)*, `…000002`→108_bwana_event_log, `…120507`→108_bwana_event_log | `108_bwana_event_log` recorded **twice** (different timestamps). Repo's `108` is `108_rls_audit_gap_tables`. A bare `108` row (null name) also exists. |
| **109** | `109`*(bare)*, `…120512`→109_reconcile_migration_ledger_gaps | Bare `109` (null name) + a reconcile migration. Repo's `109` is `109_function_search_path_repin`. |

**Out-of-order application confirmed:** `095_jobs_user_facing_view_v2` (`20260607092607`) was applied **after** all three `107_*` rows (`20260605…`–`20260607092458`), even though 95 < 107. And `102_jobs_dedupe_key_unique` (`20260604205316`) sorts after `106` (`20260604060001`). The ledger's timestamp ordering does not follow the numeric prefixes.

---

## 4. Missing-from-prod list

Every repo file whose **prefix number does not appear in the live ledger** (66 files). Classification for **re-application safety**:

- **SAFE** — only idempotent DDL (`CREATE TABLE/INDEX IF NOT EXISTS`, `ALTER TABLE … ADD COLUMN IF NOT EXISTS`, `CREATE OR REPLACE`, `INSERT … ON CONFLICT`).
- **RISKY** — contains `DROP`, `ALTER COLUMN … TYPE`, `RENAME`, unconditional `UPDATE/DELETE`, or non-idempotent seed `INSERT`.
- **UNKNOWN** — could not be cleanly classified; manual review needed.

A **⚠ already-applied** flag means the live schema already contains this migration's effect (verified in §6) — so the ledger is missing the row, **not** the schema. Re-running such a file blindly is what makes the RISKY ones dangerous.

| Prefix | File | Class | Re-application hazard | Schema state |
|---|---|---|---|---|
| 001 | 001_initial_schema.sql | RISKY | `CREATE TABLE` without `IF NOT EXISTS` | ⚠ applied as `create_core_tables` |
| 002 | 002_admin_and_preferences.sql | SAFE | — | ⚠ applied |
| 003 | 003_frontend_overhaul_and_tiers.sql | RISKY | `ALTER COLUMN` + tier-rename `UPDATE` + `DROP CONSTRAINT` | ⚠ applied |
| 004 | 004_cv_generations_and_admin_views.sql | SAFE | — | ⚠ applied as `create_cv_generations_table` |
| 005 | 005_super_standard_tier_and_interview_prep.sql | RISKY | non-idempotent `UPDATE subscriptions` | ⚠ applied |
| 006 | 006_email_notifications_and_tier_limits.sql | RISKY | non-idempotent `UPDATE subscriptions` | ⚠ applied |
| 007 | 007_align_embedding_dim_to_768.sql | RISKY | `ALTER COLUMN embedding TYPE vector(768) USING NULL` (destroys embeddings) | ⚠ applied |
| 014 | 014_filter_expired_from_matching.sql | RISKY | `DELETE FROM matches` (destructive) | ⚠ likely applied |
| 015 | 015_cv_structured_sections.sql | SAFE | — | ⚠ likely applied |
| 016 | 016_jobs_richer_schema.sql | SAFE | — | ⚠ applied (jobs richer cols present) |
| 017 | 017_otp_codes_now_hashed.sql | SAFE | — | ⚠ likely applied |
| 018 | 018_data_subject_rights.sql | RISKY | `ALTER COLUMN … DROP NOT NULL` + FK drop/recreate | ⚠ likely applied |
| 019 | 019_user_consent.sql | RISKY | `UPDATE users SET consent_accepted_at = NOW()` backfill | ⚠ applied (`consent_accepted_at` present) |
| 020 | 020_legal_docs.sql | SAFE | — | ⚠ applied (`legal_docs` present) |
| 021 | 021_widen_otp_code_for_hash.sql | RISKY | `ALTER COLUMN otp_codes.code TYPE varchar(64)` (unguarded) | ⚠ likely applied |
| 022 | 022_add_word_count_to_cv_generations.sql | SAFE | — | ⚠ applied (`word_count` present) |
| 023 | 023_backfill_dropped_skills.sql | SAFE | — | ⚠ likely applied |
| 024 | 024_skills_embedding_and_canonical.sql | SAFE | — | ⚠ likely applied |
| 063 | 063_seed_legal_docs.sql | SAFE | — | partially (legal_docs seeded) |
| 063 | 063_trusted_devices_and_sensitive_actions.sql | RISKY | `UPDATE users SET otp_channel_preference` (no WHERE) | ⚠ applied (`otp_channel_preference` present) |
| 065 | 065_llm_usage_log.sql | SAFE | — | ⚠ applied (`llm_usage_log` present) |
| 068 | 068_admin_contact_and_sources.sql | RISKY | `UPDATE jobs SET is_active=false` backfill | ⚠ applied (`scraping_sources`, `admin_published` present) |
| 081 | 081_welcome_email_sent.sql | SAFE | — | ⚠ applied as `welcome_email_sent` |
| 082 | 082_migration_ledger_backfill.sql | SAFE | — | ⚠ applied as `migration_ledger_backfill` |
| 085 | 085_security_invoker_views.sql | SAFE | — | ⚠ applied as `security_invoker_views` |
| 086 | 086_jobs_html_render.sql | SAFE | — | ⚠ applied (`description_html`, `section_html` present) |
| 087 | 087_jobs_closure_view.sql | SAFE | — | ⚠ likely applied |
| 110 | 110_belt_and_suspenders_backfill.sql | RISKY | `UPDATE` nulls `jobs.apply_url/contact_phone/contact_whatsapp` | unclear |
| 113 | 113_match_shares.sql | SAFE | — | ⚠ applied (`match_shares` present) |
| 118 | 118_drop_dead_jobs_columns.sql | **RISKY** | `DROP COLUMN` × 8 on `jobs` | **NOT applied** — all 8 columns still live (see §6) |
| 119 | 119_user_notifications_auto_match_channels.sql | SAFE | — | unclear |
| 120 | 120_add_faqs_and_tier_marketing.sql | RISKY | non-idempotent seed `INSERT`; `ADD COLUMN` w/o `IF NOT EXISTS` | partial |
| 121 | 121_scrape_targets.sql | SAFE | — | ⚠ applied (`scrape_targets` present) |
| 123 | 123_advanced_referral_growth.sql | SAFE | — | ⚠ applied (`users.first_payment_at` present) |
| 124 | 124_tenders_expanded_fields.sql | SAFE | — | ⚠ applied (all expanded tender cols present) |
| 125 | 125_tender_tier_config.sql | SAFE | — | ⚠ applied (`tender_tier_config` present) |
| 126 | 126_student_verification.sql | SAFE | — | ⚠ applied (`is_student`, `student_verification_status` present) |
| 127 | 127_companies_and_procurement_sources.sql | SAFE | — | ⚠ applied (`companies`, `procurement_sources` present) |
| 128 | 128_cv_template_preferences.sql | SAFE | — | ⚠ applied (`cv_template_preference` present) |
| 129 | 129_jobs_company_id_backfill.sql | SAFE | — | ⚠ applied (`jobs.company_id` present) |
| 130 | 130_tenders_bucket.sql | SAFE | — | ⚠ storage bucket |
| 131 | 131_tender_docs_bucket.sql | SAFE | — | ⚠ storage bucket |
| 132 | 132_admin_review_actions.sql | SAFE | — | ⚠ applied (`admin_review_actions` present) |
| 133 | 133_tender_ingestion_runs.sql | SAFE¹ | `CREATE TABLE` w/o `IF NOT EXISTS` (would error if re-run) | ⚠ applied (`tender_ingestion_runs` present, no `heartbeat_at`) |
| 134 | 134_hotfix_add_company_id_to_views.sql | SAFE | — | ⚠ likely applied |
| 135 | 135_add_enable_yearly_pricing.sql | SAFE | — | ⚠ likely applied |
| 139 | 139_define_is_admin_and_review_policies.sql | SAFE | — | unclear (post-138) |
| 140 | 140_add_jobs_dedupe_key.sql | SAFE | — | ⚠ applied (`jobs.dedupe_key` present) |
| 141 | 141_guard_expired_jobs_cron.sql | SAFE | — | unclear |
| 142 | 142_employer_job_posts.sql | SAFE | — | ⚠ applied (`jobs.employer_id`, `listing_paid_at` present) |
| 143 | 143_company_logos_and_contact_quota.sql | SAFE | — | ⚠ likely applied |
| 146 | 146_credit_matches_atomic.sql | SAFE | — | unclear |
| 147 | 147_notification_failures.sql | SAFE | — | ⚠ applied (`notification_failures` present) |
| 148 | 148_downgrade_subs_pgcron.sql | SAFE | — | unclear |
| 149 | 149_growth_automation.sql | SAFE | — | ⚠ applied (`users.last_active_at`, growth tables present) |
| 150 | 150_employer_shortlist_credits.sql | SAFE | — | ⚠ applied (`employer_shortlist_*` present) |
| 151 | 151_weekly_digest_channels.sql | SAFE | — | unclear |
| 152 | 152_saved_searches.sql | SAFE | — | ⚠ applied (`saved_searches` present) |
| 153 | 153_notification_queue.sql | SAFE | — | ⚠ applied (`notification_queue` present) |
| 154 | 154_seo_gsc_snapshots.sql | SAFE | — | ⚠ applied (`seo_gsc_snapshots` present) |
| 155 | 155_government_skills_pipeline.sql | SAFE | — | ⚠ applied (`training_institutions`, `users.training_institution_id` present) |
| 156 | 156_institutions_skills_pipeline.sql | SAFE | — | ⚠ applied (`institution_*` present) |
| 157 | 157_apprenticeship_placement_indexes.sql | SAFE | — | ⚠ likely applied |
| 158 | 158_universities_and_student_profile.sql | SAFE | — | ⚠ applied (`universities`, `users.university_id` present) |
| 159 | 159_student_ids_storage_bucket.sql | SAFE | — | ⚠ storage bucket |
| 160 | 160_tender_ingestion_heartbeat.sql | SAFE | — | **NOT applied** — `heartbeat_at` missing (see §6, §8) |

Totals: **66 files** missing from the ledger — **52 SAFE, 14 RISKY, 0 UNKNOWN**. ¹`133` uses a bare `CREATE TABLE` (no `IF NOT EXISTS`); it is non-destructive but would **error** if replayed against the now-existing table.

**The key takeaway of §4:** the ledger is missing ~66 rows, but the *database* is not 66 migrations behind — most of `014–024`, `063–135`, and `139–159` are **already applied out-of-band**. The only two genuinely un-applied to the schema are **`118`** (the column drop — deliberately never run) and **`160`** (`heartbeat_at`). This mismatch is exactly why a blind `supabase db push` is dangerous: it would try to replay the 14 RISKY files (e.g. `DELETE FROM matches`, `DROP COLUMN`, `ALTER COLUMN … TYPE`, non-idempotent seeds) against a schema that already has their effects.

---

## 5. Applied-but-not-in-repo list

Ledger rows whose name does **not** cleanly match any repo filename (**27 rows**). These indicate SQL run directly against Supabase (dashboard SQL editor / manual `psql`) rather than from a committed file.

| version | ledger name | Nearest repo file under same prefix | Interpretation |
|---|---|---|---|
| 108 | *(null)* | — | Bare integer version, no name — hand-inserted ledger row |
| 109 | *(null)* | — | Bare integer version, no name — hand-inserted ledger row |
| 20260419111928 | create_core_tables | *(none — no prefix)* | Initial schema applied under an ad-hoc name (≈ repo `001`) |
| 20260419112002 | create_functions_triggers_rls | *(none)* | Functions/triggers/RLS split of the initial schema (≈ part of `001`) |
| 20260501111541 | create_cv_generations_table | *(none)* | ≈ repo `004` applied under ad-hoc name |
| 20260510112023 | 009_fix_match_rpc_type_mismatch_v2 | 009_fix_match_rpc_type_mismatch | Hotfix iteration not committed as its own file |
| 20260510112451 | 009_fix_match_rpc_type_mismatch_v3 | 009_fix_match_rpc_type_mismatch | Hotfix iteration not committed as its own file |
| 20260530082054 | welcome_email_sent | 081_welcome_email_sent | Applied without the `081_` prefix |
| 20260530082107 | migration_ledger_backfill | 082_migration_ledger_backfill | Applied without the `082_` prefix |
| 20260530204535 | security_invoker_views | 085_security_invoker_views | Applied without the `085_` prefix |
| 20260601054319 | 088_employer_portal_rls_policies | 088_employer_rls_policies | Name drift (`_portal_` inserted) |
| 20260603081919 | 099_admin_stats_job_review_counts | 099_match_dismiss_note | Different content under same prefix — no matching file |
| 20260603100001 | 091_cv_generations_rls_scope_down | 091_cv_generations_rls_scope | Name drift (`_down`) |
| 20260603100003 | 093_bwana_escalation_log | 093_bwana_phase2_faq_analytics_tickets | Different content under same prefix |
| 20260603100004 | 094_admin_notifications_schema | 094_bwana_user_escalation_email | Different content under same prefix |
| 20260603100005 | 095_jobs_user_facing_view | 095_job_closure_lifecycle | Different content under same prefix |
| 20260603100006 | 096_employer_portal_extensions | 096_free_tier_promo_one_month | Different content under same prefix |
| 20260603100007 | 097_match_dismiss_fields | 097_match_dismiss_feedback | Name drift / different content |
| 20260603100008 | 098_user_notifications_table | 098_zambia_skill_aliases | Different content under same prefix |
| 20260604205316 | 102_jobs_dedupe_key_unique | 102_admin_stats_jobs_active_public | Different content under same prefix |
| 20260605000001 | 107_rls_reference_tables_read | 107_dedupe_key_trigger_insert_only | Different content under same prefix |
| 20260605000002 | 108_bwana_event_log | 108_rls_audit_gap_tables | Different content under same prefix |
| 20260605082004 | 107_public_read_rls_policies | 107_dedupe_key_trigger_insert_only | Different content under same prefix |
| 20260607092458 | 107_rls_public_read_reference_tables | 107_dedupe_key_trigger_insert_only | Different content under same prefix |
| 20260607092607 | 095_jobs_user_facing_view_v2 | 095_job_closure_lifecycle | Different content under same prefix (applied after 107s) |
| 20260607120507 | 108_bwana_event_log | 108_rls_audit_gap_tables | Duplicate of the earlier 108_bwana row |
| 20260607120512 | 109_reconcile_migration_ledger_gaps | 109_function_search_path_repin | Different content under same prefix |

**Conclusion:** at least **19 distinct logical migrations** (prefixes 091, 093, 094, 095×2, 096, 097, 098, 099, 102, 107×3, 108×2, 109, plus the bare `108`/`109`) were **authored and run directly against production** and never committed to the repo under a matching name. The repo files that *do* carry those prefixes (`091_cv_generations_rls_scope`, `093_bwana_phase2…`, `095_job_closure_lifecycle`, `107_dedupe_key_trigger_insert_only`, `108_rls_audit_gap_tables`, `109_function_search_path_repin`, …) are **different migrations that were never applied to prod under those names**. The repo and prod diverged around prefix 091 and never reconverged until the `136–138` tail.

---

## 6. Column-existence sanity table

For each target table: does it exist in prod, and does the live column set match what the repo's `CREATE`/`ALTER` statements build? The **"code-referenced but missing"** column is the one that produces a 500.

| Table | Exists in prod? | Live cols | Live vs repo-HEAD expectation | Flag |
|---|---|---|---|---|
| `public.jobs` | ✅ | 75 | Live has **8 extra** columns (`ocr_source_text`, `whatsapp_message_id`, `hybrid_days_per_week`, `equity_offered`, `bonus_structure`, `reporting_structure`, `manages_others`, `success_metrics`) that repo `118` drops. `118` is unshipped, so live is a *superset*. | ⚠ harmless (extra cols; code no longer selects them) |
| `public.tenders` | ✅ | 35 | Matches repo `122` + `124` exactly (incl. `authenticity_*`, `procuring_entity_verified`, `bid_security_*`). `124` is **not** in the ledger yet the columns exist → applied out-of-band. | OK |
| `public.tender_ingestion_runs` | ✅ | 8 | Has `133`'s columns; **missing `heartbeat_at`** (added only by unshipped `160`). | 🔴 **500 risk — see below** |
| `public.business_profiles` | ✅ | 8 | Matches repo `122`. | OK |
| `public.companies` | ✅ | 21 | Matches repo `127`. `127` not in ledger → applied out-of-band. | OK |
| `public.procurement_sources` | ✅ | 20 | Matches repo `127`. Applied out-of-band. | OK |
| `public.users` | ✅ | 60 | Superset of repo across `001…158` (incl. `university_id`, `training_institution_id`, `last_active_at`, `first_payment_at`, `cv_template_preference`). | OK |
| `public.subscriptions` | ✅ | 11 | `matches_used`/`matches_limit` **absent** (dropped by `036`, which *is* applied). Repo HEAD does not expect them either. | ⚠ see note |
| `public.matches` | ✅ | 22 | Matches repo (incl. `location_score`, `recency_score`, `batch_run_id`, `dismiss_*`). | OK |
| `public.cv_generations` | ✅ | 11 | Matches repo (incl. `match_id`, `source`, `cv_id`). | OK |

### 🔴 The one column that will 500: `tender_ingestion_runs.heartbeat_at`

`heartbeat_at` does **not exist** in the live table, but the backend at repo HEAD reads and writes it:

- `apps/backend/app/services/tender_ingestion.py`
  - `supabase.table("tender_ingestion_runs").update({"heartbeat_at": datetime.now(timezone.utc).isoformat()}).eq("id", run_id)` — written on every source iteration of the ingest loop.
  - `… .update({"status":"failed", …}).eq("status","running").lt("heartbeat_at", cutoff)` — the zombie-run reaper filters on `heartbeat_at`.
- `apps/backend/main.py` calls `cleanup_zombie_tender_ingestion_runs(get_supabase())` **at application startup**, which executes the `.lt("heartbeat_at", cutoff)` query above.

Against production (no `heartbeat_at` column) PostgREST returns `42703 column … does not exist`, i.e. the tender-ingestion service **and the startup cleanup path are already failing** until `160` is applied. This is the direct dependency that gates PR P.

### ⚠ Secondary note: `subscriptions.matches_used` / `matches_limit`

Migration `036` dropped both columns and prod reflects that (they are gone). The codebase references `matches_used`/`matches_limit` heavily, but the backend now computes them from `matches.credited_at` (`get_credited_match_count`) and `tier_config.matches_limit` (`get_effective_match_limit`) — see `app/services/match_quota.py`, `app/api/v1/subscription.py`, `app/api/v1/admin.py`. The Pydantic `Subscription` schema exposes them as *response* fields populated from those computed values, not from a `subscriptions.*` read. No live `SELECT`/`UPDATE` of the dropped columns was found, so this is **not** a current 500 — but the webhook idempotency comments in `app/api/v1/webhooks.py` mention resetting `matches_used`; confirm no code path writes `subscriptions.matches_used` before the next subscription change ships. Flagged for manual review.

---

## 7. Recommended reconciliation plan

The database schema is **ahead of** the ledger, and the repo file numbering has **diverged** from what actually ran. The goal is to make the ledger a truthful record of the live schema so future migrations (starting with 160) can be applied through the normal runner without replaying already-applied or RISKY files.

### P0 — Required before ANY new migration is applied through the runner

**P0.1 — Freeze the runner.** Do **not** run `supabase db push` / `supabase migration up` against prod until P0.2 completes. A push today would attempt the 66 unrecorded migrations, including `DROP COLUMN` (`118`), `DELETE FROM matches` (`014`), `ALTER COLUMN … TYPE` (`007`, `021`, `038`), and non-idempotent seeds (`120`), several against a schema that already has their effect.

**P0.2 — Backfill the ledger to match the live schema (record-only, no DDL replay).** For every prefix whose effect is already in the database (verified in §6: essentially `014–024`, `063`, `065`, `068`, `081`, `082`, `085`, `086`, `087`, `113`, `121`, `123–135`, `139`, `140`, `142`, `143`, `147`, `149`, `150`, `152`, `153`, `154`, `155`, `156`, `158`, `159`), insert a ledger row **without executing the file**. This mirrors what `082_migration_ledger_backfill` and `109_reconcile_migration_ledger_gaps` already did for earlier ranges. Run each row only after confirming the object exists:

```sql
-- Example (repeat per already-applied migration, monotonic timestamp > 20260624190003):
INSERT INTO supabase_migrations.schema_migrations (version, name)
VALUES ('20260702120001', '133_tender_ingestion_runs')
ON CONFLICT (version) DO NOTHING;
```

Do **not** backfill `118` (its `DROP COLUMN` was intentionally never applied) or `160` (handled in P0.3). Leave `118` as an explicit, tracked decision.

**P0.3 — Apply migration 160 and record it.** `160`'s statements are idempotent and its only prerequisite (`tender_ingestion_runs` with `status`/`started_at`) exists in prod. Apply its exact SQL, then record it:

```sql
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

INSERT INTO supabase_migrations.schema_migrations (version, name)
VALUES ('20260702120100', '160_tender_ingestion_heartbeat')
ON CONFLICT (version) DO NOTHING;
```

This clears the active 500 in the tender-ingestion service and the startup zombie-cleanup (§6).

**P0.4 — Reconcile the duplicate/bare ledger rows.** Leave the historical duplicates in place (removing them changes nothing at runtime), but document them: the bare `108`/`109` rows and the triple `107_*` / double `108_bwana_event_log` / `095_v2` rows are the fingerprints of the manual fixes. Add a `docs/` note (or extend `ROLLBACK_NOTES.md`) mapping each orphan ledger name (§5) to the SQL that actually ran, so future engineers can reproduce prod.

### P1 — Rename repo files to eliminate prefix collisions (no prod change)

*(Renames are out of scope for this read-only PR — listed as the follow-up.)* Give each colliding file a unique, monotonic prefix, reserving numbers prod has not consumed:

- `063_trusted_devices_and_sensitive_actions.sql` → `161_trusted_devices_and_sensitive_actions.sql`
- `074_billing_email_log.sql` → `162_billing_email_log.sql` (keep `074_cv_generations_match_link.sql`, the row prod recorded)
- `122_admin_scraper_upgrades.sql` → `163_admin_scraper_upgrades.sql` (keep `122_add_tenders_and_business_profiles.sql`, which prod recorded) — and add `IF NOT EXISTS` to its `ADD COLUMN` while renaming.

Also normalise the misleading in-file header comments flagged `(sic)` in §2 (e.g. `123`, `131`, `149`, `151`, `152`, `155–157`) so the header number matches the filename.

### P2 — Establish a canonical baseline

Once P0 makes the ledger truthful, cut a single **squash/baseline migration** that documents the current live schema as canonical:

```bash
supabase db dump --schema public > infra/supabase/migrations/164_baseline_schema.sql   # generated from prod
```

Commit it as a **reference baseline** (guarded with `IF NOT EXISTS` / `CREATE OR REPLACE` throughout, or marked "baseline — do not auto-apply"), and archive `001–160` under `infra/supabase/migrations/_archive/`. From `164` onward, enforce in CI: one file per prefix, prefix numbers strictly increasing, no direct-to-dashboard SQL (the recurring root cause here). The repo's own `083`/`106` schema-guard RPCs can be wired into CI to assert live-vs-repo column parity on every PR.

---

## 8. Migration 160 safety verdict

> **Migration 160 is SAFE to apply now *in isolation* (P0.3), and doing so is REQUIRED — but it is NOT SAFE to deploy through the standard migration runner until the ledger is reconciled (P0.1–P0.2).**

**Why SAFE (and required) in isolation.** `160`'s SQL is fully idempotent — `ADD COLUMN IF NOT EXISTS`, a guarded backfill `UPDATE … WHERE heartbeat_at IS NULL`, and `CREATE INDEX IF NOT EXISTS`. Its only dependency, `public.tender_ingestion_runs` with `status` and `started_at`, **exists in production** (§6). Applying just these statements cannot fail or lose data. It is not merely safe but **necessary**: per §6, the backend already references `tender_ingestion_runs.heartbeat_at` in `tender_ingestion.py` and in the startup path `cleanup_zombie_tender_ingestion_runs` (`main.py`), so the tender-ingestion service is **already 500-ing** in prod for lack of this column. Applying 160 fixes an active outage.

**Why NOT SAFE through the runner yet.** Per §5, prod head is `138` while the ledger is missing ~66 repo prefixes — but per §4/§6 most of those (`123–159`, the tender/company/student schema) are **already applied out-of-band**, and the ledger's names diverge from the repo (§5). A `supabase db push` that "catches up to 160" would attempt to replay everything the ledger lacks, including **14 RISKY files** — `118_drop_dead_jobs_columns` (`DROP COLUMN` × 8), `014` (`DELETE FROM matches`), `007/021/038` (`ALTER COLUMN … TYPE`), `120` (non-idempotent seed), `133` (bare `CREATE TABLE` that would error on the existing table) — against a schema that already contains their effects. That path risks errors and data loss unrelated to 160 itself.

**Bottom line:** Apply P0.1 → P0.2 → **P0.3 (migration 160)** in that order. 160 goes in safely and closes the `heartbeat_at` 500; the surrounding ledger reconciliation is what makes the *deploy* safe, not 160's own SQL.

---

### Appendix — verification notes

- 154/154 migration files byte-verified against their Git blob SHAs (`git hash-object` == GitHub blob SHA), so §2 fingerprints are over exact committed bytes.
- Live reads used only `SELECT` (ledger, `information_schema.tables`, `information_schema.columns`). No `apply_migration`, `INSERT`, `UPDATE`, or DDL was executed against Supabase.
- Code references were confirmed via GitHub code search over `apps/backend/app` and `apps/backend/main.py` at commit `80bd7d51`.

---

## 9. Reconciliation applied (PR U)

Branch: `fix/reconcile-migration-ledger-u` — P0 items from §7 only (no P1/P2 auto-fixes).

- [x] **P0.1 — Runner freeze documented** in `infra/supabase/migrations/README.md` (do not `db push` until ledger reconciled).
- [x] **P0.2 — Ledger backfill SQL committed** as `161_reconcile_ledger.sql`:
  - Block A: 18 §5 dashboard-authored migration names (`091`–`109` orphans).
  - Block B: 49 repo migration names whose schema is live but missing ledger rows.
  - Excludes `118` (intentionally unshipped) and `160` (P0.3, separate operator step).
- [x] **P0.4 — Collision documentation** as `162_rename_collisions.sql` (comments only).
- [x] **Prefix collision renames (repo)**:
  - `063_trusted_devices_and_sensitive_actions.sql` → `163_trusted_devices_and_sensitive_actions.sql`
  - `074_billing_email_log.sql` → `164_billing_email_log.sql`
  - `122_admin_scraper_upgrades.sql` → `165_admin_scraper_upgrades.sql`
  - Canonical unchanged: `063_seed_legal_docs`, `074_cv_generations_match_link`, `122_add_tenders_and_business_profiles`, `107_dedupe_key_trigger_insert_only`, `108_rls_audit_gap_tables`
- [x] **`infra/supabase/migrations/README.md`** added (conventions + audit reference).
- [ ] **P0.3 — Apply `160_tender_ingestion_heartbeat`** — operator step (not auto-run by this PR).

**Not in PR U (deferred):** P1 header-comment normalisation, P2 baseline squash, `118` ship decision, `IF NOT EXISTS` hardening on `165_admin_scraper_upgrades`.
