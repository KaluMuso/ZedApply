# Migration Rollback Notes

Per the immutability rule (AGENTS.md §2, IMPORTANT RULE #8), rollbacks are
performed as **new, higher-numbered forward migrations**, never by editing or
deleting applied files. This file records the inverse operation for each
remediation migration so a rollback can be authored quickly if needed.

> Stage 0 safety: before applying any of these in production, capture the current
> function definition for audit/rollback:
> `SELECT pg_get_functiondef('public.match_jobs_for_user(uuid,real,integer)'::regprocedure);`

## Stage 1 — Database (branch `cursor/stage1-database-fixes-8648`)

### C1 — satisfied by `138_match_jobs_power_semantic_with_hidden_employer.sql` (master)

Stage 1 originally proposed `136_restore_anisotropy_semantic_scoring.sql`, but
prefix `136` is taken by `136_match_tenders_return_card_fields.sql` on master.
C1 is delivered by migration **138** (POWER(5) semantic + hidden-employer filter
+ search_path re-pin). See `test_migration_138_match_jobs_power_hidden_employer.py`.

- **Rollback:** create `NNN_revert_semantic_to_linear.sql` that re-applies the 071
  body verbatim (linear `(1 - distance) * 50`), keeping `SET search_path`.

### 139_define_is_admin_and_review_policies.sql (C3)

- **Effect:** defines `public.is_admin()` (SECURITY DEFINER, fail-closed) and
  idempotently recreates the `admin_review_actions` RLS policy.
- **Rollback:** generally leave in place (additive). If required: drop/recreate
  policy per 132 body; only `DROP FUNCTION public.is_admin()` if unused.

### 140_add_jobs_dedupe_key.sql (C2)

- **Effect:** adds `jobs.dedupe_key` + `idx_jobs_dedupe_key_active`; backfills NULL keys.
- **Rollback:** `DROP INDEX IF EXISTS idx_jobs_dedupe_key_active; ALTER TABLE public.jobs DROP COLUMN IF EXISTS dedupe_key;` — re-breaks 107 trigger; prefer leaving in place.

### 141_guard_expired_jobs_cron.sql (H8)

- **Effect:** idempotent guarded (re)schedule of `zedcv-deactivate-expired-jobs`.
- **Rollback:** `SELECT cron.unschedule('zedcv-deactivate-expired-jobs');`

### Deleted: `061_fix_semantic_scoring_scale.sql`

- **Why safe:** never applied to prod ledger; effect delivered by 137+138 on master.

### Deleted: `136_restore_anisotropy_semantic_scoring.sql`

- **Why safe:** prefix collision with `136_match_tenders`; redundant with 138.

## Stage 5 — Reliability (branch `cursor/stage5-reliability-8648`)

### 146_credit_matches_atomic.sql (M3)

- **Effect:** RPC `credit_matches_for_cycle` — atomic monthly match crediting.
- **Rollback:** `DROP FUNCTION IF EXISTS public.credit_matches_for_cycle(uuid, uuid[], integer, timestamptz, timestamptz);`

### 147_notification_failures.sql (R2)

- **Effect:** dead-letter table `notification_failures`.
- **Rollback:** `DROP TABLE IF EXISTS public.notification_failures;`

### 148_downgrade_subs_pgcron.sql (R3/H9)

- **Effect:** pg_cron fallback `zedcv-downgrade-expired-subscriptions` at 03:00 UTC.
- **Rollback:** `SELECT cron.unschedule('zedcv-downgrade-expired-subscriptions');`

## Matching audit 2026-07-06 (AUDIT_2026_07_06_MATCHING.md)

### 177_match_scoring_null_experience_and_location.sql (F2 + F3)

- **Effect:** `compute_experience_score` returns neutral 0.75 (was 1.0) when the
  job states no experience requirements; `match_jobs_for_user` v5 awards the
  10 location points on case-insensitive containment (user location within job
  location or vice versa) instead of exact string equality. Semantic ramp,
  weights, floor 35, hidden-employer filter, signature all preserved from 166.
- **Rollback:** new higher-numbered migration re-applying the 166
  `match_jobs_for_user` body and the 060 `compute_experience_score` body
  (both recorded verbatim in their files).

### 188_match_skills_text_fallback_non_job_exclusion.sql (matching quality 2026-11-28)

- **Effect:** `match_jobs_for_user` v9 — skills component also scores overlap of
  the user's skills/aliases against job title + requirements + description when
  `job_skills` is empty/sparse; generic skills ignored; sparse job_skills ratio
  shrunk (denominator >= 3); non-job listings (courses, webinars, scholarships)
  excluded. Adds `norm_skill_term()` and `is_non_job_title()`. Weights unchanged.
- **Rollback:** new higher-numbered migration re-applying the 182
  `match_jobs_for_user` body; then `DROP FUNCTION public.is_non_job_title(text, text), public.norm_skill_term(text);`

### 192_skill_gate_weights.sql (owner matching rules 2026-11-28)

- **Effect:** `match_jobs_for_user` v10 — skill gate (>= 3 shared skills OR >= 30%
  of the job's non-generic listed skills; shared = union of job_skills and text
  matches), weights 35 semantic / 40 skills / 10 experience / 10 location / 5
  recency, new return columns `skills_matched_count` and `job_skills_total`.
- **Rollback:** `DROP FUNCTION public.match_jobs_for_user(uuid, real, integer);`
  then re-run the `match_jobs_for_user` body from 188 (verbatim in that file) in
  a new higher-numbered migration. Then re-run `scripts/rescore_matches.py --all --apply`.

### 193_match_rpc_perf.sql (match RPC perf, 57014 statement timeouts 2026-11-28)

- **Effect:** `match_jobs_for_user` v11 — same signature, GRANTs, scoring and
  results as v10 (192), but the user's skill/alias terms are normalised once into
  arrays, the cheap filters + semantic gate (sim >= 0.624) run first in a
  MATERIALIZED `cand` CTE, and the text overlap (strpos per term) runs only on
  those candidates. Prod profile: owner 13.4s -> ~0.1s, normal user 1.2s -> ~0.09s.
- **Rollback:** re-run `192_skill_gate_weights.sql` (it DROPs and recreates the
  function; no data changes, so no rescore needed).

### 194_gate_min_two_skills_floor.sql (gate floor + sparse-job skills fix, 2026-11-29)

- **Effect:** `match_jobs_for_user` v12 — same signature, GRANTs, columns and 193
  performance structure. Gate is now >= 3 shared skills OR (>= 2 shared AND >= 30%
  of the job's non-generic listed skills); a single shared skill never passes.
  Fixes the job_skills ratio: a job listing fewer than 3 skills is padded to 3
  slots at its mean IDF (the old `GREATEST(idf_sum, 3.0)` floor compared an IDF sum
  with a count, so 1 shared of 1 listed gave the full 40/40).
- **Rollback:** re-run `193_match_rpc_perf.sql` (it DROPs and recreates the
  function; no data changes). Then re-run `scripts/rescore_matches.py --all --apply`
  if stored matches were rescored under 194.

### 195_jobs_apply_source_listing_page.sql (apply_source 'listing_page', 2026-11-29)

- **Effect:** `jobs_apply_source_check` additionally allows `'listing_page'`
  (apply on the LinkedIn / GoZambiaJobs listing page itself).
- **Rollback:** first `UPDATE jobs SET apply_source = 'source_fallback' WHERE
  apply_source = 'listing_page'`, then re-run `190_jobs_apply_source_widen.sql`.

### 197_black_friday_trial.sql
Safe to roll back before the campaign scripts run with `--apply`:
`DROP TABLE public.campaign_sends; DROP TABLE public.plan_grants; ALTER TABLE public.users DROP COLUMN match_quota_window_start; ALTER TABLE public.subscriptions DROP COLUMN grant_campaign;`
and re-run the `downgrade_expired_subscriptions()` body from 053. After a campaign ran, `plan_grants` holds every prior value; keep it.

### 198_non_job_free_programmes_any_type.sql (hide free courses labelled internship, 2026-11-29)

- **Effect:** `public.is_non_job_title` only (same signature). Strong course titles
  (free ... programme/course/training, "... 101", skills/short/online programme,
  webinar, bootcamp, workshop, masterclass, scholarship, bursary, open day) are
  non-jobs for every employment_type, including internship/apprenticeship/
  industrial_attachment. Other patterns still skip those types. `match_jobs_for_user`
  is unchanged.
- **Rollback:** re-run the `CREATE OR REPLACE FUNCTION public.is_non_job_title`
  block from `188_match_skills_text_fallback_non_job_exclusion.sql`. No data changes.
