# ZedApply — Remediation Master Plan

**Companion to:** `AUDIT_2026_06_24.md` (PR #368)
**Plan date:** 2026‑06‑24
**Validated against revision:** `d098730` (current `HEAD`)
**Status:** ✅ **Phases 1–6 complete.** Stages 1–6 merged to `master` (PRs #376–#390). Phase 6 re-audit: `AUDIT_REAUDIT_2026_06_25.md` (score **62 → 81**, conditional go for prod deploy).

**Goal:** raise the platform from **62/100** to **≥90** across Security, Reliability, Maintainability, and Production Readiness.

---

## How to read this document

- **Phase 1** validates each audit finding against the live code (Confirmed / Partially Confirmed / Already Fixed / False Positive) with fresh evidence.
- **Phase 2** maps the dependencies that constrain *how* each fix must be made.
- **Phase 3** gives root cause / impact / risk per confirmed issue.
- **Phase 4** is the staged roadmap (Stage 0 safety → Stage 6 testing), each stage a **separate branch/PR**, critical first.
- **Phases 5–6** describe the execution and re‑audit protocol to run after approval.

---

# PHASE 1 — Audit Validation

**Method:** Each finding was re‑checked by reading the cited files at `HEAD`. Because the audit was produced at the *same commit* the codebase is on now, nothing has been "Already Fixed" since; however several items are **Partially Confirmed** (real but already partially mitigated) and the nuances change the fix. Evidence references are file:line at `d098730`.

### 1.1 Validation table

| ID | Title | Severity | Status | Evidence (file:line) | Affected files | Fix dependencies |
|----|-------|----------|--------|----------------------|----------------|------------------|
| **C1** | HEAD semantic‑scoring fix is dead (migration ordering) | Critical | **Confirmed** | `061_fix_semantic_scoring_scale.sql:67‑70` (POWER 5) overwritten by `071_match_jobs_hidden_employer.sql:5,63` (linear); `git show --stat d098730` shows 061 added at HEAD | `infra/supabase/migrations/061_*`, `071_*` | Must keep `071` employer filter + alias cols; consumers in `matching.py`, frontend Zod |
| **C2** | 4 duplicate migration prefixes + repo ≠ prod | Critical | **Confirmed** | `uniq -d` → `061,063,074,122`; `107_dedupe_key_trigger_insert_only.sql` assumes `jobs.dedupe_key` never created; `082_migration_ledger_backfill.sql` | `infra/supabase/migrations/*`, `scripts/check_migration_collisions.sh`, `.github/workflows/migration-guard.yml` | Renames must not collide with applied prod ledger; CI guard change |
| **C3** | `is_admin()` undefined → fresh apply aborts at 132 | Critical | **Confirmed** | grep for `FUNCTION ... is_admin` → none; `132_admin_review_actions.sql:16‑20` uses `public.is_admin()` | `infra/supabase/migrations/132_*` | New migration must be ordered after 132 OR define before; RLS policy dependency |
| **C4** | Webhooks fail open when secret unset | Critical | **Partially Confirmed** | `webhooks.py:167‑176` (loud warning, not hard fail); `whatsapp_scraper_webhook.py:28‑39` | `webhooks.py`, `whatsapp_scraper_webhook.py`, `main.py:65`, `core/config.py` | Mirror `lenco_startup.py` fail‑fast; only in `ENV=production` |
| **H1** | `admin` role can escalate to `superadmin` | High | **Confirmed** | router `dependencies=[Depends(require_admin)]` `admin.py:109`; `update_user_role` `admin.py:1442‑1454` allows `superadmin`, no per‑route guard | `admin.py`, `core/deps.py` | Many routes share router dep; need per‑route `require_superadmin` |
| **H2** | Shared admin/ingest key blast radius | High | **Confirmed** | `resolve_admin_api_key` = `admin_api_key or ingest_api_key` `config.py:225‑227`; used by tier price patch `tier_config_routes.py:164` | `config.py`, `admin_auth.py`, all `require_admin_api_key` callers | Splitting keys touches every cron caller + n8n env |
| **H3** | DPO webhook logs raw body (PII) | High | **Confirmed** | `webhooks.py:326` `logging.info(f"DPO webhook received: {raw_body[:500]}")` | `webhooks.py` | None (additive redaction) |
| **H4** | OpenAPI ↔ route drift, no CI guard | High | **Confirmed** | duplicate `/admin/trigger-renewal-reminders` `openapi.yaml:4929,4990`; ~140 paths vs ~185 routes; `ci_openapi_ts_guard.py:11‑14` one‑way only | `docs/openapi.yaml`, `scripts/`, CI | Large; do incrementally |
| **H5** | SSRF in deep‑link enrichment | High | **Confirmed** | `deep_link_enricher.py:66‑76` `AsyncClient(follow_redirects=True)`, no IP/host filter | `deep_link_enricher.py` | Job ingest/enrich callers |
| **H6** | LLM daily cost cap defaults OFF + fails open | High | **Confirmed** | `config.py` `llm_daily_spend_cap_usd`/`token_cap` default `0`; `llm_budget.py:58‑66` skips when Supabase down | `config.py`, `llm_budget.py` | None (config + guard logic) |
| **H7** | n8n `scrape_targets` cron broken (URL **and** auth) | High | **Confirmed (worse than reported)** | workflow url `={{FASTAPI_URL}}/admin/scrape-targets/trigger` (no `/api/v1`) + `x-admin-api-key`; route `admin_scrape.py:64‑67` uses `require_admin` (**JWT Bearer**, not API key) | `scrape_targets_cron_hourly.json`, `admin_scrape.py` | **Backend change required**: route must accept ingest/admin key |
| **H8** | `deactivate_expired_jobs` pg_cron unconditional | High | **Confirmed** | `067_job_expiration_cron.sql:51‑54` (no `IF EXISTS pg_extension` guard) | `067_*` (immutable) → new migration | Fresh apply only |
| **H9** | Tier feature‑gating reads denormalized column | High | **Confirmed** | `tier_gating.py:239‑242` reads `users.subscription_tier`; downgrade is n8n‑only | `tier_gating.py`, `subscription_expiry_daily.json` | Pairs with R3 (pg_cron fallback) |
| **M1** | Non‑constant‑time API‑key compare | Medium | **Confirmed** | `admin_auth.py:23` `supplied == expected`; `jobs.py:126` | `admin_auth.py`, `jobs.py` | None |
| **M2** | PostgREST filter‑string injection | Medium | **Confirmed** | `jobs.py:521‑525` (no `max_length`); `companies.py:68`, `internships.py:72` | those + schemas | Service‑role bypasses RLS |
| **M3** | Match credit non‑atomic (TOCTOU over‑credit) | Medium | **Confirmed** | `matching.py:481‑513` read‑then‑loop‑update | `matching.py`, possibly new RPC | Multiple match triggers |
| **M4** | Deprecated `GET /matches/{user_id}` bypasses quota | Medium | **Confirmed** | `matches.py:642‑750` live RPC, no credit | `matches.py`, `openapi.yaml` | Frontend usage check before removal |
| **M5** | Digest cron timezone off by ~2h | Medium | **Confirmed** | `daily_digest_dual_channel.json` cron `0 7 * * *`, no `settings.timezone` | that workflow | n8n server TZ assumption |
| **M6** | Duplicate/legacy/orphan n8n workflows | Medium | **Confirmed** | `notification_digest_every_24h.json`, `daily_digest_workflow.json` (dead node), `subscription_renewal_reminder*.json` ×2 | those JSON files | Live n8n activation state |
| **M7** | No backend coverage gate; no E2E | Medium | **Confirmed** | `ci.yml` runs `pytest tests/` no `--cov`; no Playwright/Cypress | `.github/workflows/`, `apps/frontend` | New test infra |
| **M8** | Frontend job HTML not client‑sanitized | Medium | **Confirmed** | `JobDescription.tsx:134‑138,184,222` no `rehype-sanitize` | `JobDescription.tsx` | Backend bleach assumption |
| **L1** | Doc contradictions (tiers/payments/AI) | Low | **Confirmed** | `ARCHITECTURE.md` (Mwana/Lenco) vs code (free/starter…, Lenco primary, OpenRouter) | docs | None |
| **L2** | 27 `any` in frontend | Low | **Confirmed** | grep `: any|as any` = 27 in `apps/frontend/src` | `api.ts`, admin tabs | None |
| **L3** | Files >300 lines | Low | **Confirmed** | `admin.py` 2339, `jobs.py` 1339, `cv.py` 1131… | many | Refactor risk |
| **I1** | Social posting (FB/IG/LinkedIn/TikTok/YT) absent | Info | **Confirmed** | no Graph/posting code anywhere | — | Product decision, not a bug |

**No findings were downgraded to False Positive.** C4 is **Partially Confirmed** only because the code already emits a loud warning and Lenco already fails fast — the gap is the *absence of fail‑fast for the WhatsApp secrets*, not a missing check entirely. H7 is **worse** than the audit stated (auth‑model mismatch requires a backend change, not just a URL edit).

### 1.2 Validation gate
✅ Phase 1 complete. All Critical/High items confirmed with current‑code evidence. Proceeding to dependency analysis.

---

# PHASE 2 — Dependency Analysis

These dependencies dictate the **safe order** of changes and what each fix must not break.

### 2.1 Backend dependencies

```mermaid
flowchart TD
  subgraph Auth
    deps["core/deps.py\nget_current_user / require_admin / require_superadmin"]
    adminauth["core/admin_auth.py\nrequire_admin_api_key"]
    cfg["core/config.py\nresolve_admin_api_key = admin_api_key OR ingest_api_key"]
  end
  subgraph Matching
    rpc["DB RPC match_jobs_for_user"]
    matchingsvc["services/matching.py\nstore_matches / credit_matches_for_cycle"]
    matchroutes["api/v1/matches.py"]
    batch["services/batch_matching.py"]
    digest["services/daily_digest.py"]
  end
  subgraph Billing
    webhooks["api/v1/webhooks.py (DPO+Lenco)"]
    subbill["services/subscription_billing.py"]
    tiergate["core/tier_gating.py"]
    activate["DB RPC activate_subscription_after_payment"]
  end
  cfg --> adminauth
  deps --> matchroutes
  adminauth --> matchroutes
  rpc --> matchingsvc --> matchroutes
  rpc --> batch --> matchingsvc
  rpc --> digest
  webhooks --> subbill --> activate
  subbill --> tiergate
  matchroutes --> tiergate
```

**Critical edges for this plan:**
- **Matching consumers (M4, M3, C1):** `match_jobs_for_user` is read by `matching.py` (`store_matches`, `credit_matches_for_cycle`), `batch_matching.py`, `daily_digest.py`, and the deprecated `matches.py:642`. **Column names + `35` floor are an invariant** (AGENTS.md §2). C1's migration must keep all return columns (incl. legacy `vector_score/skill_score/bonus_score/final_score`) and the employer filter from `071`.
- **Auth (H1, H2, M1):** Every `/admin/*` route inherits `require_admin` at the router (`admin.py:109`). Converting specific routes to `require_superadmin` is *additive per‑route*. Splitting `ADMIN_API_KEY` from `INGEST_API_KEY` changes `resolve_admin_api_key` and **every** `require_admin_api_key` caller (cron routes in `admin_ingest.py`, `admin_notifications.py`, `tier_config_routes.py`, `jobs.py` ingest) **and** the matching n8n env vars — high blast radius, must be staged carefully with backward‑compat (accept both during transition).
- **Billing (H9, R3):** `tier_gating.py` reads `users.subscription_tier`; the only writer that downgrades is the n8n `downgrade_expired_subscriptions` cron. Adding a pg_cron fallback (R3) reduces H9's window.

### 2.2 Database dependencies

```mermaid
flowchart LR
  m007["007 vector(768)"] --> m060["060 match_jobs v2 weights"]
  m060 --> m061f["061 POWER(5) (HEAD, dead)"]
  m060 --> m071["071 redefine RPC linear + employer filter"]
  m071 --> m090["090 search_path pin"]
  m071 -. "C1 fix" .-> m136["136 restore POWER(5)+employer (NEW)"]
  m107["107 dedupe trigger"] -. "assumes" .-> dk["jobs.dedupe_key + idx (MISSING)"]
  m132["132 admin_review policies"] -. "calls" .-> isadmin["public.is_admin() (MISSING)"]
  m067["067 pg_cron unconditional"]
```

**Ordering rules (IMPORTANT RULES #2, #8):**
- All new migrations get the **next free integer** (current max = `135` → new files `136+`). Never edit `061`/`071`/`132`.
- C1 fix (`136`) must run **after** `071` to win on fresh apply, and be a *new* file so prod (ledger at 135) actually applies it.
- C3 (`is_admin()`): because `132` is already applied in prod but **fails on fresh apply**, the function must be created in a migration that fresh environments run before `132`. Since we cannot insert before applied history, the safe approach is: (a) add `137_define_is_admin.sql` that `CREATE OR REPLACE`s the function (fixes prod + future), and (b) make `132` idempotent‑safe is impossible (immutable) — so document that fresh rebuilds must run `137` then re‑run `132`’s policy block, OR fold a guarded policy‑creation into `137`. **Decision: `137` defines `is_admin()` AND (idempotently) creates the `132` policies that failed, using `DROP POLICY IF EXISTS` + `CREATE POLICY`.**
- C2 dedupe_key: `138_add_jobs_dedupe_key.sql` creates column + partial unique index `IF NOT EXISTS` (no‑op on prod, fixes fresh).
- C2 collisions: rename the lexicographically‑later file of each colliding pair to the next free integer **only if it is NOT yet applied in prod**. Per `082` backfill + ledger, prefixes ≤080 are applied; **061/063/074 are already in prod and must NOT be renamed** (would desync ledger). Instead: (i) the dead `061_fix_semantic_scoring_scale.sql` is *new* (only at HEAD, not applied) → **safe to delete/rename**; (ii) `122` pair — verify ledger; likely applied → leave, but fix the CI guard to tolerate historically‑applied collisions while blocking *new* ones.

### 2.3 n8n dependencies

```mermaid
flowchart TD
  cron["Cron triggers"] --> http["HTTP → backend /api/v1/admin/*"]
  http --> auth2["require_admin_api_key (ingest/admin key) OR require_admin (JWT)"]
  scrapetgt["scrape_targets_cron"] -. "BROKEN: wrong path + JWT-only route" .-> route["/admin/scrape-targets/trigger require_admin"]
  digest2["daily_digest_dual_channel"] --> tz["TZ assumption (server UTC)"]
  err["(missing) central error workflow"]
```

- **H7 fix is cross‑stage:** the cleanest fix changes `admin_scrape.py:64` route to `require_admin_or_ingest_key` (matching `admin_tenders.py`) **(Stage 2/backend)** AND fixes the workflow URL+header **(Stage 3/n8n)**. Both must ship together or the cron stays broken.
- Error/notification workflows (Stage 3) depend on a WAHA/Resend alert channel already proven by `sentry_whatsapp_alert.json`.

### 2.4 Infrastructure dependencies

| Component | Depends on | Failure blast radius | Relevant findings |
|---|---|---|---|
| Supabase | pgvector, pg_cron | Matching, all data | C1,C2,C3,H8,R3 |
| OCI VM | docker‑compose (backend, n8n, WAHA) | All API + automation | M7, scaling |
| WAHA | session WORKING, persistent volume | OTP, digests | R2 (retry) |
| Gemini | quota → OpenRouter fallback | Embeddings | H6 |
| OpenRouter | credits, circuit breaker | LLM features | H6 |
| Resend | domain verified | Email/OTP | R2 |
| Lenco | API key + webhook HMAC | Payments | C4, R3 |
| Vercel | `NEXT_PUBLIC_*`, build | Frontend | M8, L2 |

### 2.5 Implementation risks (from dependencies)
1. **Matching invariant** — any RPC change risks the `35` floor / column contract → frontend `/matches` break. Mitigate with golden‑value SQL tests (Stage 6) before merge.
2. **Auth key split** — naive split breaks every cron + n8n env simultaneously. Mitigate with dual‑accept transition window.
3. **Migration renames** — renaming an *applied* migration desyncs the prod ledger (the exact mistake `066/067` fixed). Only rename **unapplied** files.
4. **require_superadmin conversion** — if applied at router level it could lock out legitimate `admin` ops; must be **per‑route**.

---

# PHASE 3 — Root Cause Analysis (confirmed issues)

| ID | Root cause | User impact | Revenue impact | Security impact | Perf/Reliability impact | Risk |
|----|-----------|-------------|----------------|-----------------|-------------------------|------|
| C1 | **Migration ordering** — fix numbered below the later redefine; prod ledger already past 061 | Poor/irrelevant matches in feed + digests (core product value) | Churn; undermines paid “priority matching” | — | Wasted WhatsApp/email sends on bad matches | **Critical** |
| C2 | **Production drift + migration hygiene** — manual prod edits, missing DDL, prefix reuse | — | — | — | Cannot rebuild staging/DR; failed clean deploys | **Critical** |
| C3 | **Missing function (config/code drift)** — policy references undefined fn | — | — | RLS policy absent on fresh DB | Migration run aborts | **Critical** |
| C4 | **Security oversight / fail‑open default** — warn instead of refuse | Spam/forged digests; job injection if ingest on | Trust damage | Unauthenticated webhook in misconfig | — | **Critical (config‑gated)** |
| H1 | **Design flaw** — doc says superadmin, router enforces admin | — | — | Privilege escalation admin→superadmin | — | **High** |
| H2 | **Design flaw** — single shared secret | — | — | One leak → tier prices, crons, ingest | — | **High** |
| H3 | **Security oversight** — debug‑style logging left in | — | — | Payment PII in logs | Log volume | **High** |
| H4 | **Process gap** — no route↔spec guard | — | — | — | Contract rot; frontend/integrator drift | **High** |
| H5 | **Missing validation** — no SSRF filter | — | — | Internal network/metadata access | — | **High** |
| H6 | **Configuration default** — caps off, guard fails open | Degraded UX on overrun | **Budget blowout > $30/mo** | — | — | **High** |
| H7 | **Config + design mismatch** — wrong path + JWT‑only route | Stale dynamic scrape targets → fewer fresh jobs | Fewer matches → churn | — | Automation silently dead | **High** |
| H8 | **Migration robustness** — unconditional `cron.schedule` | — | — | — | Fresh apply fails w/o pg_cron | **High** |
| H9 | **Design flaw** — gate on denormalized column | Expired users keep paid features | **Revenue leak** | — | Depends on single n8n cron | **High** |
| M1 | Security oversight (`==`) | — | — | Timing side‑channel on secrets | — | Medium |
| M2 | Missing input validation | — | — | Filter manipulation / exposure | — | Medium |
| M3 | Design flaw (non‑atomic) | Over/under‑credited quota | Minor leak | — | Concurrency bug | Medium |
| M4 | Legacy endpoint left active | Quota bypass | Minor leak | — | — | Medium |
| M5 | Config (TZ) | Digests at wrong hour | Engagement | — | — | Medium |
| M6 | Config drift (duplicate workflows) | Double notifications | Annoyance/churn | — | Wasted sends | Medium |
| M7 | Process gap (no gate/E2E) | Regressions reach prod | — | — | Reliability blind spots | Medium |
| M8 | Missing client sanitization | — | — | Stored XSS if backend bleach bypassed | — | Medium |

---

# PHASE 4 — Master Implementation Plan

**Branching model (per IMPORTANT RULE: separate PRs, critical first):**

| Stage | Branch | Merge order | Gate to proceed |
|-------|--------|-------------|-----------------|
| 0 | (docs only, this plan + runbooks) | — | Approval of this plan |
| 1 Database | `cursor/stage1-database-fixes-8648` | **1st** | Migration tests green; dry‑run on staging branch |
| 2 Security | `cursor/stage2-security-fixes-8648` | 2nd | Auth/security tests green |
| 3 n8n | `cursor/stage3-n8n-fixes-8648` | 3rd (after S2 backend bits) | Workflow JSON validates; endpoint smoke |
| 4 OpenAPI | `cursor/stage4-openapi-contract-8648` | 4th | Route↔spec guard green |
| 5 Reliability | `cursor/stage5-reliability-8648` | 5th | Atomicity + retry tests green |
| 6 Testing | folded into each stage + `cursor/stage6-e2e-8648` | continuous | E2E smoke green |

Each stage produces a **Change Report** (files, lines, tests, residual risk) and does not advance until its validation gate passes (IMPORTANT RULE #9, Phase 5 protocol).

---

## Stage 0 — Safety (do before any change)

**Backup strategy**
- Supabase: confirm PITR/daily backup exists; take an on‑demand snapshot before Stage 1 (`supabase db dump` to off‑box storage; record timestamp).
- Capture current `match_jobs_for_user` definition: `SELECT pg_get_functiondef('public.match_jobs_for_user(uuid,real,integer)'::regprocedure);` → store in PR description for rollback.
- Export current n8n workflows (live) before importing fixed JSON.

**Rollback strategy**
- **DB functions:** every new migration is paired with a documented inverse (e.g. `136` rollback = re‑apply `071` body). Functions use `CREATE OR REPLACE` so rollback is a forward migration restoring the prior body — never a destructive drop in prod.
- **Schema additions** (`dedupe_key`, `is_admin`): additive + `IF NOT EXISTS` → rollback is optional `DROP ... IF EXISTS` in a new migration, but generally leave (harmless).
- **Code:** each stage is a revertable PR; no force‑push/amend.
- **n8n:** keep exported pre‑change JSON; re‑import to roll back.

**Migration rollback specifics**
- Never edit applied migrations (RULE #8). Rollbacks are *new* higher‑numbered migrations.
- Maintain a `infra/supabase/migrations/ROLLBACK_NOTES.md` mapping each new migration → inverse SQL.

**Database recovery plan**
- If a migration aborts mid‑run: restore from the Stage‑0 snapshot to a Supabase preview branch, validate, then promote. Document in `docs/disaster_recovery.md` (already referenced; verify it’s current).

**Production verification checklist (run after each stage)**
- [ ] `GET /api/v1/health` all green (waha, redis, resend, gemini, openrouter, vapid).
- [ ] Smoke a real match for a seeded user; confirm low‑similarity jobs <35 (Stage 1).
- [ ] OTP send/verify round trip (WAHA).
- [ ] Lenco K10 test payment → tier upgrade (only when billing touched).
- [ ] n8n manual‑run each changed workflow; confirm 2xx + side effect.
- [ ] No new Sentry error spike for 30 min.

---

## Stage 1 — Critical Database Fixes  (branch `cursor/stage1-database-fixes-8648`, merge 1st)

**Files to modify / create**
1. `infra/supabase/migrations/136_restore_anisotropy_semantic_scoring.sql` *(new)* — `CREATE OR REPLACE FUNCTION public.match_jobs_for_user(uuid,real,integer)` copying `071`’s body verbatim **except** the semantic term → `POWER(GREATEST(0,(1 - (j.embedding <=> v_user_embedding))),5) * 50`. Preserves: employer‑hidden filter, all return columns incl. legacy aliases, `35` floor, `search_path` pin. *Why:* C1 — only a higher‑numbered new file both wins on fresh apply and reaches prod.
2. `infra/supabase/migrations/137_define_is_admin_and_review_policies.sql` *(new)* — `CREATE OR REPLACE FUNCTION public.is_admin() RETURNS boolean LANGUAGE sql SECURITY DEFINER SET search_path = public, pg_catalog` (checks `users.role IN ('admin','superadmin')` for `auth.uid()`); then `DROP POLICY IF EXISTS` + recreate the `132` policies idempotently; `REVOKE ALL ... FROM anon, authenticated; GRANT EXECUTE ... TO service_role`. *Why:* C3.
3. `infra/supabase/migrations/138_add_jobs_dedupe_key.sql` *(new)* — `ALTER TABLE jobs ADD COLUMN IF NOT EXISTS dedupe_key text;` + `CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_dedupe_key_active ON jobs(dedupe_key) WHERE is_active;` + backfill existing rows via the same key logic as `107` trigger. *Why:* C2 reproducibility.
4. `infra/supabase/migrations/139_guard_expired_jobs_cron.sql` *(new)* — re‑schedule `deactivate_expired_jobs` guarded by `IF EXISTS (SELECT 1 FROM pg_extension WHERE extname='pg_cron')`. *Why:* H8 (does not edit `067`).
5. **Delete** `infra/supabase/migrations/061_fix_semantic_scoring_scale.sql` (unapplied dead file; removes the 061 collision). *Why:* C1/C2. (Safe: only exists at HEAD, never in prod ledger.)
6. `scripts/check_migration_collisions.sh` + `.github/workflows/migration-guard.yml` — check **all** prefixes; allowlist historically‑applied collisions (`063,074,122`) so new collisions fail but legacy ones don’t block. *Why:* C2 prevention.
7. `infra/supabase/migrations/ROLLBACK_NOTES.md` *(new)*.

**Tests (Stage 6 subset, in this PR)**
- `apps/backend/tests/test_migration_136_semantic_scoring.py` — golden values: similarity 0.75 → semantic ≈ 11.8 (<35 with no other points); 0.95 → ≈ 38.6. Assert employer‑hidden rows excluded and all alias columns present.
- Extend `test_migration_guard.sh` for the new collision rule.
- Apply‑from‑scratch test (CI staging dry‑run) must pass through `139` without `is_admin` error.

**Risks remaining after Stage 1:** matching weights touch an invariant (needs explicit approval); prod must run `136‑139` in a controlled window with the verification checklist.

---

## Stage 2 — Security Fixes  (branch `cursor/stage2-security-fixes-8648`, merge 2nd)

**Files & changes**
1. `apps/backend/app/core/webhook_startup.py` *(new)* + wire in `main.py:65` — `assert_webhook_secrets_production_ready(settings)`: if `ENV/lenco_environment == production`, `assert settings.waha_webhook_secret` and `assert settings.whatsapp_scraper_webhook_token`. *Why:* C4 (mirror `lenco_startup.py`).
2. `apps/backend/app/api/v1/admin.py` — add `Depends(require_superadmin)` per‑route on `update_user_role` (1442), `re-embed`, hard job delete; keep router `require_admin` for the rest. *Why:* H1. (Per‑route, additive — RULE #3 dependency check done in Phase 2.)
3. `apps/backend/app/core/config.py` + `admin_auth.py` — introduce **separate** `admin_api_key`; `resolve_admin_api_key` returns `admin_api_key` only for privileged routes, while a new `require_ingest_key` covers cron/ingest. **Transition:** accept either key for one release (dual‑accept) with a deprecation log, then drop ingest‑as‑admin. *Why:* H2. Update `.env.example`, `infra/production/.env.example`, n8n env docs.
4. `apps/backend/app/core/admin_auth.py:23` + `jobs.py:126` — `hmac.compare_digest`. *Why:* M1.
5. `apps/backend/app/services/deep_link_enricher.py` — pre‑resolve host, block private/loopback/link‑local IPs and non‑http(s) schemes before fetch; cap redirects + enforce final‑URL re‑check. *Why:* H5.
6. `apps/backend/app/api/v1/webhooks.py:326` — drop raw‑body log; log masked metadata only. *Why:* H3.
7. `apps/backend/app/api/v1/admin_scrape.py:64` — change `trigger_scrape` to `require_admin_or_ingest_key` (matches `admin_tenders.py`). *Why:* H7 backend half (pairs with Stage 3).
8. JWT review (H‑low): consider shortening access TTL via env (no code change required if config‑driven); document.

**Tests:** `test_webhook_startup.py` (prod missing secret → refuses), `test_admin_superadmin_routes.py` (admin gets 403 on role change), `test_admin_key_split.py` (ingest key rejected on privileged route during/after transition), SSRF unit test (private IP blocked), compare_digest behavior.

**Risks remaining:** key‑split rollout must update OCI + n8n env in the same maintenance window; document in runbook.

---

## Stage 3 — Automation (n8n) Fixes  (branch `cursor/stage3-n8n-fixes-8648`, merge after Stage 2 backend)

**Priority order**
1. **`scrape_targets_cron_hourly.json`** — fix URL to `…/api/v1/admin/scrape-targets/trigger`; switch header to `x-ingest-api-key` (now accepted after Stage 2 #7). *Why:* H7.
2. **`daily_digest_dual_channel.json`** — add `"settings": { "timezone": "Africa/Lusaka" }` (and audit all cron workflows for explicit TZ). *Why:* M5.
3. **Duplicate workflows** — mark `notification_digest_every_24h.json`, `daily_digest_workflow.json` as deprecated (README + `active:false`); delete one of the two `subscription_renewal_reminder*.json`; remove hardcoded phones from `bwana_chat_pipeline.json` (require `$env`). *Why:* M6.
4. **Retries** — add HTTP node retry (`retryOnFail`, maxTries 3, waitBetween) to ingest/cron HTTP nodes; drop `neverError:true` on scraper fetches OR branch to an alert on error. *Why:* reliability.
5. **Central error workflow** *(new `infra/n8n/error_handler.json`)* — n8n error trigger → WAHA/Resend alert (reuse `sentry_whatsapp_alert.json` pattern); set as the error workflow for all crons. Plus a **zero‑job‑run alert** for the scraper.

**Tests:** JSON schema/lint validation in CI (`scripts/n8n_sync.py` already exists — extend); manual run smoke documented in runbook.

**Risks remaining:** n8n live activation is manual on OCI — provide an explicit activation checklist (which to enable/disable).

---

## Stage 4 — API Contract Fixes  (branch `cursor/stage4-openapi-contract-8648`, merge 4th)

1. `scripts/ci_openapi_route_guard.py` *(new)* — load `app.openapi()` paths, diff against `docs/openapi.yaml` path set; fail on routes missing from spec (allowlist intentional internal routes like `/test-error`). Wire into `schema_guard.yml`.
2. Backfill missing paths into `docs/openapi.yaml`: tenders, internships, companies, business‑profile, procurement, student‑verification, boosters, match‑cards, cv‑templates/preview, admin scrape/tenders/referrals/skills, `POST /jobs/ingest`, **`POST /webhooks/lenco`**.
3. Remove duplicate `/admin/trigger-renewal-reminders` (keep one); fix stale “OpenAI” prose → OpenRouter; mark `POST /subscription/pay` deprecated (410) consistently.
4. Decide M4: either re‑implement `GET /matches/{user_id}` to credit, or remove from code + spec after frontend usage check (RULE #5).

**Tests:** the new guard is the test; add a unit asserting zero drift.

**Risks remaining:** spec backfill is large — do in reviewable chunks; guard prevents future drift.

---

## Stage 5 — Reliability Improvements  (branch `cursor/stage5-reliability-8648`, merge 5th)

1. **Match credit atomicity (M3)** — new migration `140_credit_matches_atomic.sql` adding an RPC `credit_matches_for_cycle(p_user_id, p_limit)` that atomically selects+updates uncredited rows within a single statement/transaction; refactor `matching.py` to call it. *Why:* eliminate TOCTOU.
2. **Notification reliability (R2)** — wrap WAHA `send_whatsapp_message` and Resend sends in bounded retry (reuse `app/lib/retry.py` pattern), idempotent on `user_notifications` upsert; add a lightweight dead‑letter (`notification_failures` table) for repeated failures. *Why:* R2.
3. **Billing reliability (R3/H9)** — new migration `141_downgrade_subs_pgcron.sql` scheduling `downgrade_expired_subscriptions()` via pg_cron (guarded) as a fallback to n8n; optionally switch `tier_gating` feature checks to consult active subscription state. *Why:* revenue leak window.
4. **LLM budget (H6)** — set sane non‑zero defaults via env in prod; make `assert_llm_daily_budget` **fail closed** (or degrade) when Supabase unreachable; alert on daily sum.

**Tests:** atomicity test with simulated concurrency; retry/idempotency tests; pg_cron schedule presence test.

**Risks remaining:** atomic credit RPC changes a hot path — needs load sanity check.

---

## Stage 6 — Testing (continuous + `cursor/stage6-e2e-8648`)

- **Database tests:** migration apply‑from‑scratch in CI (staging branch), `136` golden values, `is_admin` presence, dedupe_key uniqueness, rollback‑notes sanity.
- **Backend tests:** security (webhook fail‑fast, superadmin gating, key split, SSRF, compare_digest), matching golden values, atomic credit concurrency.
- **Integration tests (mocked):** Lenco webhook/verify, WAHA send+retry, Resend send+retry+classify, OpenRouter retry/circuit, Gemini embed+fallback.
- **E2E (new, Playwright smoke):** Register → Upload CV → Receive Matches → Purchase Subscription → Receive Notifications. Add `apps/frontend/e2e/` + a CI job (can run against a seeded test backend or fully mocked API).
- **CI hardening:** add backend `pytest-cov` gate (start at current %, ratchet up); make `pip-audit`/`npm audit` blocking on High; add route↔spec guard.

---

# PHASE 5 — Execution Protocol (after approval)

For **each** stage, in order:
1. **Show files to be modified** (from Phase 4) + re‑confirm dependencies (RULE #1).
2. **Explain why** each change is needed (link to finding ID).
3. **Generate code** — additive, backward‑compatible (RULES #6,#7); new migrations only (RULE #8).
4. **Run tests** — `cd apps/backend && python3 -m pytest tests/` and frontend `npm test`; new tests must pass (RULE #9).
5. **Verify functionality** — Stage‑0 production verification checklist items relevant to the stage.
6. **Update documentation** — OpenAPI/AGENTS/runbooks/ROLLBACK_NOTES as touched.
7. **Commit** (one logical change per commit) → push → open the stage PR.

**After every stage — Change Report:** files modified, lines changed, tests passed, risks remaining. **Do not proceed** to the next stage until the current stage’s validation gate passes.

---

# PHASE 6 — Final System Review (after all stages)

Re‑run the full audit methodology and produce a **Before/After**:

| Dimension | Before | Target |
|---|---|---|
| Security | ~55 | ≥90 |
| Reliability | ~58 | ≥90 |
| Maintainability | ~65 | ≥85 |
| Production Readiness | 62 | ≥90 |

Deliver: remaining‑risk register (Critical/High/Medium/Low), production‑readiness score, and a **go/no‑go recommendation** for production deployment.

---

# Decision Log (this plan)

| Decision | Rationale |
|---|---|
| C1 fix = new migration `136`, not edit of `071` | Immutability rule; new file applies to prod (ledger past 135) and wins on fresh apply |
| Delete dead `061_fix_*` rather than rename | It is unapplied (HEAD‑only); deletion removes the collision without ledger desync |
| Do **not** rename applied collisions (063/074/122) | Renaming applied migrations desyncs prod ledger (the `066/067` lesson); fix the CI guard instead |
| `is_admin()` in `137` recreates `132` policies idempotently | `132` is immutable and currently broken on fresh apply |
| Auth key split uses dual‑accept transition | Avoids simultaneous breakage of all crons + n8n env |
| `require_superadmin` applied per‑route, not router‑wide | Avoids locking legitimate `admin` operations |
| Separate PR per stage, critical merged first | Matches the explicit instruction and limits blast radius |

---

**⏸️ Awaiting approval.** On approval, I will begin **Stage 1 only**, on its own branch, and stop for review per the Phase 5 protocol. Please confirm specifically that the **matching‑weights invariant change (C1)** is approved, since AGENTS.md §2 requires explicit sign‑off for it.

---

## Phase 6 outcome (2026-06-25)

See **`AUDIT_REAUDIT_2026_06_25.md`** for the full before/after report.

| Dimension | Before | After | Target |
|---|---|---|---|
| Security | ~55 | **84** | ≥90 |
| Reliability | ~58 | **86** | ≥90 |
| Maintainability | ~65 | **74** | ≥85 |
| Production Readiness | 62 | **81** | ≥90 |

**Decision:** ✅ Conditional GO to deploy remediation (migrations 136–157 + checklist). ❌ No-GO for “≥90 production-grade” until P1/P2 residual risks close.
