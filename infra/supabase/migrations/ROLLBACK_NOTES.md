# Migration Rollback Notes

Per the immutability rule (AGENTS.md §2, IMPORTANT RULE #8), rollbacks are
performed as **new, higher-numbered forward migrations**, never by editing or
deleting applied files. This file records the inverse operation for each
remediation migration so a rollback can be authored quickly if needed.

> Stage 0 safety: before applying any of these in production, capture the current
> function definition for audit/rollback:
> `SELECT pg_get_functiondef('public.match_jobs_for_user(uuid,real,integer)'::regprocedure);`

## Stage 1 — Database (branch `cursor/stage1-database-fixes-8648`)

### 136_restore_anisotropy_semantic_scoring.sql
- **Effect:** redefines `match_jobs_for_user` with `POWER(similarity,5)*50` semantic term (v3); preserves 071's employer filter, alias columns, weights, floor 35, signature; re-pins `search_path`.
- **Rollback:** create `NNN_revert_semantic_to_linear.sql` that re-applies the 071 body verbatim (linear `(1 - distance) * 50`), keeping the `SET search_path = public, pg_catalog` clause. Do **not** drop and leave the function absent.

### 137_define_is_admin_and_review_policies.sql
- **Effect:** defines `public.is_admin()` (SECURITY DEFINER, fail-closed) and idempotently recreates the `admin_review_actions` RLS policy.
- **Rollback:** generally leave in place (additive; resolves prod drift). If required: `DROP POLICY IF EXISTS "Admins can manage admin_review_actions" ON public.admin_review_actions;` then recreate matching the original 132 body. Only `DROP FUNCTION IF EXISTS public.is_admin();` if no policy references it.
- **Residual:** truly-from-zero applies still abort at 132 (immutable). See file header.

### 138_add_jobs_dedupe_key.sql
- **Effect:** adds `jobs.dedupe_key` + `idx_jobs_dedupe_key_active`; backfills NULL keys.
- **Rollback:** `DROP INDEX IF EXISTS idx_jobs_dedupe_key_active; ALTER TABLE public.jobs DROP COLUMN IF EXISTS dedupe_key;` — but this re-breaks the 107 trigger reference; prefer leaving in place.

### 139_guard_expired_jobs_cron.sql
- **Effect:** idempotent guarded (re)schedule of `zedcv-deactivate-expired-jobs`.
- **Rollback:** `SELECT cron.unschedule('zedcv-deactivate-expired-jobs');` (only if intentionally disabling job expiration).

### Deleted: 061_fix_semantic_scoring_scale.sql
- **Why safe:** the file was added only at HEAD (`d098730`) and was never applied to the production migration ledger, so deletion cannot desync prod. Its intended effect is delivered correctly by 136.
- **Restore (not recommended):** `git revert`/re-add the file — but it is dead code (overwritten by 071 on fresh apply, unreachable on prod). Use 136 instead.
