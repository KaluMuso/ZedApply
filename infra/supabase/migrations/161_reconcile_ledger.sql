-- P0.2 ledger reconciliation (MIGRATION_LEDGER_AUDIT.md §7).
-- Record-only: no DDL replayed. Operator runs in Supabase SQL Editor after P0.1
-- freeze and before applying 160 (P0.3).
--
-- Block A — §5 "Applied-but-not-in-repo" (~19 dashboard-authored migrations).
-- Block B — P0.2 repo filenames whose schema is live but missing ledger rows.
--
-- Versions sort after 138 (20260624190003) and before 160 (20260702120100+).
-- Idempotent: ON CONFLICT (version) DO NOTHING.
BEGIN;

INSERT INTO supabase_migrations.schema_migrations (version, name)
VALUES
    -- Block A: §5 out-of-band dashboard SQL (names from audit §5 table)
    ('20260702120001', '091_cv_generations_rls_scope_down'),
    ('20260702120002', '093_bwana_escalation_log'),
    ('20260702120003', '094_admin_notifications_schema'),
    ('20260702120004', '095_jobs_user_facing_view'),
    ('20260702120005', '095_jobs_user_facing_view_v2'),
    ('20260702120006', '096_employer_portal_extensions'),
    ('20260702120007', '097_match_dismiss_fields'),
    ('20260702120008', '098_user_notifications_table'),
    ('20260702120009', '099_admin_stats_job_review_counts'),
    ('20260702120010', '102_jobs_dedupe_key_unique'),
    ('20260702120011', '107_rls_reference_tables_read'),
    ('20260702120012', '107_public_read_rls_policies'),
    ('20260702120013', '107_rls_public_read_reference_tables'),
    ('20260702120014', '108_bwana_event_log'),
    ('20260702120015', '108_bwana_event_log'),
    ('20260702120016', NULL),
    ('20260702120017', '109_reconcile_migration_ledger_gaps'),
    ('20260702120018', NULL),
    -- Block B: P0.2 repo migrations applied OOB (§4 / §7 P0.2)
    ('20260702120019', '014_filter_expired_from_matching'),
    ('20260702120020', '015_cv_structured_sections'),
    ('20260702120021', '016_jobs_richer_schema'),
    ('20260702120022', '017_otp_codes_now_hashed'),
    ('20260702120023', '018_data_subject_rights'),
    ('20260702120024', '019_user_consent'),
    ('20260702120025', '020_legal_docs'),
    ('20260702120026', '021_widen_otp_code_for_hash'),
    ('20260702120027', '022_add_word_count_to_cv_generations'),
    ('20260702120028', '023_backfill_dropped_skills'),
    ('20260702120029', '024_skills_embedding_and_canonical'),
    ('20260702120030', '063_seed_legal_docs'),
    ('20260702120031', '063_trusted_devices_and_sensitive_actions'),
    ('20260702120032', '065_llm_usage_log'),
    ('20260702120033', '068_admin_contact_and_sources'),
    ('20260702120034', '081_welcome_email_sent'),
    ('20260702120035', '082_migration_ledger_backfill'),
    ('20260702120036', '085_security_invoker_views'),
    ('20260702120037', '086_jobs_html_render'),
    ('20260702120038', '087_jobs_closure_view'),
    ('20260702120039', '113_match_shares'),
    ('20260702120040', '121_scrape_targets'),
    ('20260702120041', '123_advanced_referral_growth'),
    ('20260702120042', '124_tenders_expanded_fields'),
    ('20260702120043', '125_tender_tier_config'),
    ('20260702120044', '126_student_verification'),
    ('20260702120045', '127_companies_and_procurement_sources'),
    ('20260702120046', '128_cv_template_preferences'),
    ('20260702120047', '129_jobs_company_id_backfill'),
    ('20260702120048', '130_tenders_bucket'),
    ('20260702120049', '131_tender_docs_bucket'),
    ('20260702120050', '132_admin_review_actions'),
    ('20260702120051', '133_tender_ingestion_runs'),
    ('20260702120052', '134_hotfix_add_company_id_to_views'),
    ('20260702120053', '135_add_enable_yearly_pricing'),
    ('20260702120054', '139_define_is_admin_and_review_policies'),
    ('20260702120055', '140_add_jobs_dedupe_key'),
    ('20260702120056', '142_employer_job_posts'),
    ('20260702120057', '143_company_logos_and_contact_quota'),
    ('20260702120058', '147_notification_failures'),
    ('20260702120059', '149_growth_automation'),
    ('20260702120060', '150_employer_shortlist_credits'),
    ('20260702120061', '152_saved_searches'),
    ('20260702120062', '153_notification_queue'),
    ('20260702120063', '154_seo_gsc_snapshots'),
    ('20260702120064', '155_government_skills_pipeline'),
    ('20260702120065', '156_institutions_skills_pipeline'),
    ('20260702120066', '158_universities_and_student_profile'),
    ('20260702120067', '159_student_ids_storage_bucket')
ON CONFLICT (version) DO NOTHING;

COMMIT;
