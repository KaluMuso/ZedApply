# Schema Drift Audit — migrations 139–165 vs production (2026-07-03)

Follow-up to the 2026-07-02 phantom-ledger incident (PR #413 / `161_reconcile_ledger.sql`
inserted ledger rows for migrations never executed; matching was down 8 days; 150, 151,
155, 156-minus-placement_outcomes, 157, 158 were re-applied on 2026-07-02).

**Method.** Every object declared in repo migrations 139–165 (tables, columns, functions,
triggers, policies, indexes, constraints, storage buckets, seeds, cron jobs) was checked
directly against production catalogs (`pg_class`, `information_schema.columns`, `pg_proc`,
`pg_trigger`, `pg_policies`, `pg_indexes`, `pg_constraint`, `storage.buckets`, `cron.job`)
via the Supabase Management API (project `<SUPABASE_PROJECT_REF>`). No object's existence was
inferred from the ledger.

## 1. Verdict

The 2026-07-02 repairs took: **no whole migration in 139–165 remains marked-applied-but-missing.**
The residual drift is four sub-objects of 156, all on `placement_outcomes`, plus ledger
bookkeeping gaps and two pieces of reverse drift (prod ahead of repo). All are fixed by
this PR (167, 168, exported 166). Both pg_cron jobs are present and active.

## 2. Marked-applied-but-missing objects (fixed by 167)

All four are declared by `156_institutions_skills_pipeline.sql` (in the ledger at
`20260702120065` and via repair row `20260702210451`):

| Object | State found in prod | Impact |
|---|---|---|
| policy `placement_outcomes_select` | missing — table had **RLS enabled with ZERO policies** | table invisible to all authenticated PostgREST reads; only service_role (backend) could read it |
| policy `placement_outcomes_admin_all` | missing | as above for writes |
| trigger `trg_placement_outcomes_touch` | missing (`_touch_updated_at()` itself exists; the other 3 triggers from 156 exist) | `updated_at` never advances on UPDATE |
| index `idx_placement_outcomes_user` | missing | slow per-user outcome lookups (table is empty today) |

Additionally: prod's `placement_outcomes.institution_id` / `cohort_id` columns (see §4)
were added via dashboard **without foreign keys**. 167 adds
`placement_outcomes_institution_id_fkey` / `placement_outcomes_cohort_id_fkey`
(0 rows in table → validation trivially safe).

Backend reference: `apps/backend/app/services/institution_analytics.py:69` selects
`sector, province, time_to_placement_days, status` by `cohort_member_id` — all present
(155 shape), service-role access, so the backend was NOT broken by the missing policies.
Repairs applied because the table is backend-referenced and 156 is marked applied.

## 3. Everything else in 139–165: verified present

- **139** `is_admin()` + `admin_review_actions` policy/RLS ✓
- **140** `jobs.dedupe_key` + `idx_jobs_dedupe_key_active` ✓ (but see §5 drift note)
- **141/148** cron jobs `zedcv-deactivate-expired-jobs` (30 2 * * *) and
  `zedcv-downgrade-expired-subscriptions` (0 3 * * *) — both exist, both `active=true`.
  (Two more jobs live: `zedcv-prune-match-batch-and-ai-cache`, `zedcv-prune-user-notifications`.)
- **142** `jobs.employer_id`, `jobs.listing_paid_at`, `idx_jobs_employer_id` ✓
- **143** `company-logos` bucket (public, 2 MB) ✓, storage policy ✓, both quota RPCs ✓
- **146** `credit_matches_for_cycle(uuid,uuid[],integer,timestamptz,timestamptz)` ✓
- **147/149/150/152/153/154** all tables, indexes, RLS, policies, seed rows (6
  automation_metrics) ✓
- **151** `user_notifications_channel_check` matches the 7-channel list verbatim ✓
- **155** all 8 tables, all indexes, `institution_admins_self` policy,
  `users.training_institution_id`, `idx_jobs_placement_types`, 13 seed institutions ✓
- **156** core 4 tables (`institutions`, `cohorts`, `institution_members`,
  `institution_invites`), all their indexes/policies/triggers, `_touch_updated_at` ✓
  (placement_outcomes tail: §2)
- **157** both partial indexes + `cohort_member_stats` view ✓
- **158** `universities` (18 seeds), 5 user columns, `users_year_of_study_check`,
  `student_verifications.university_id`, policies, touch trigger ✓
- **159** `student-ids` bucket (private, 5 MB) ✓
- **160** `tender_ingestion_runs.heartbeat_at` + partial index ✓ (ledger `20260702120000`)
- **163** `trusted_devices` (+2 indexes, RLS, owner policy), `users.otp_channel_preference` ✓
- **164** `billing_email_log` + index + RLS ✓
- **165** `scrape_targets.target_type` ✓
- Files 144/145 do not exist in the repo (renumbering gap only; no ledger rows claim them).

## 4. placement_outcomes: the 155/156 conflict and its resolution

155 (PR #394) and 156 (PR #396) both `CREATE TABLE IF NOT EXISTS placement_outcomes`
with **incompatible shapes**. Production today is a **hybrid**:

- 155's body won: `cohort_member_id uuid NOT NULL` (FK cohort_members), `outcome_type`,
  `status`, `sector`, `province`, `placed_at`, `time_to_placement_days`,
  `recorded_by_user_id`, `notes`, nullable `user_id`.
- 156's link columns `institution_id`, `cohort_id` were bolted on via dashboard (no FKs)
  so 156's `idx_placement_outcomes_institution` could be created.
- 156's variant-only columns (`placement_type`, `employer_name`, `metadata`,
  `user_id NOT NULL`) were **never** adopted — nothing in the codebase references them.

**Consolidation decision (migration 167):** canonicalise the hybrid. 155 body + 156 link
columns with real FKs + 156's remaining index/trigger/policies. Do NOT adopt 156's
variant columns. `institution_analytics.py` continues to work unchanged.

**Fresh-build caveat** (same accepted residual as 139's header): a from-zero
`supabase db push` still fails inside 156 at `idx_placement_outcomes_institution`,
because 155's table body wins the IF NOT EXISTS race and lacks `institution_id` at that
point. 156 is immutable (marked applied in prod). Fresh builds must pre-create the two
link columns before the migration run:
`ALTER TABLE public.placement_outcomes ADD COLUMN IF NOT EXISTS institution_id uuid, ADD COLUMN IF NOT EXISTS cohort_id uuid;`
— or apply 167 out-of-order first. A future squashed baseline removes this footgun.

## 5. Other drift found (report-only or fixed in this PR)

1. **`jobs.dedupe_key` is a GENERATED ALWAYS column in prod** — repo (107 + 140) declares
   a plain TEXT column maintained by an INSERT-only trigger `fn_jobs_set_dedupe_key`;
   neither the function nor any dedupe trigger exists in prod. Prod's generation
   expression also differs: it TRIMs whitespace, and being generated it **recomputes on
   UPDATE** — exactly the behaviour 107 was written to remove (Sentry ZEDCV-BACKEND-1S:
   admin edits colliding with `idx_jobs_dedupe_key_active` → 500). All 1037 rows are
   keyed and ingest dedup works, so **no repair applied** — converting a generated column
   to trigger-maintained requires column drop/re-add on the live jobs table and a product
   decision on the TRIM difference. Flagged for a follow-up PR; until then the
   ZEDCV-BACKEND-1S failure mode is still reachable via admin edits.
   Note: 140's backfill `UPDATE ... SET dedupe_key = ...` cannot ever have run against
   this column (writes to generated columns error) — corroborating that 140's ledger row
   is record-only, matching the phantom-ledger pattern.
2. **`166_recalibrate_semantic_ramp` existed only in prod** (dashboard-applied 2026-07-02,
   version `20260702210650`). It is the fix for the matching outage — it replaces 138's
   `POWER(sim,5)*50` semantic term with a measured linear ramp `((sim−0.55)/0.20)·50` in
   `match_jobs_for_user`. A repo checkout without it would rebuild the **broken** scoring.
   Exported verbatim from `schema_migrations.statements` into
   `infra/supabase/migrations/166_recalibrate_semantic_ramp.sql`.
3. **Ledger rows missing for applied migrations** (reverse of the incident: live but
   unmarked): 141, 146, 148, 151 (canonical name), 161, 162, 163 (post-rename name),
   164. Each object was catalog-verified live before recording. Fixed by
   `168_reconcile_ledger_pass2.sql`. The most important row is 163's: without it a future
   `db push` would re-run 163's **unconditional `UPDATE users SET
   otp_channel_preference='whatsapp'`**, clobbering every user's preference.
4. Ledger rows `20260702120016` / `20260702120018` have `name = NULL` (inherited from
   161's Block A). Cosmetic; left as-is.

## 6. Actions applied to production on 2026-07-03

1. `167_consolidate_placement_outcomes.sql` — FKs, index, trigger, 2 policies (all guarded).
2. `168_reconcile_ledger_pass2.sql` — 8 verified ledger rows.
3. Ledger rows for 167 and 168 themselves.

Post-apply verification: see §7 checklist results appended below the apply.

## 7. Post-apply verification (run 2026-07-03)

- [x] `placement_outcomes` has 2 policies, `trg_placement_outcomes_touch`,
      `idx_placement_outcomes_user`, both new FKs
- [x] ledger contains 141/146/148/151/161/162/163/164/167/168 rows
- [x] `cron.job` unchanged (4 jobs, all active)
