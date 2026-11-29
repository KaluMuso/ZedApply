# ZedApply (Zed CV) — Full Application Status Report

**Report date:** 2026-07-02  
**Base branch:** `master`  
**Master HEAD:** `db773d392f60cbe9e8382e05ae910b5e7e3a51c0` — *Cursor/wave4b student onboarding u2 (#403)* (2026-06-25)  
**Supabase project:** `<SUPABASE_PROJECT_REF>`  
**Purpose:** Single-file context for a fresh Claude session (Cowork / Claude Code CLI). Read this before touching code.

---

## 1. Executive summary

- **What ZedApply is:** AI job- and tender-matching SaaS for Zambia. Users upload a CV; backend parses and embeds it (`gemini-embedding-001`, 768-dim pgvector), matches against scraped jobs/tenders, and delivers digests via WhatsApp (WAHA) and email (Resend). Stack: FastAPI + Next.js 14 + Supabase + n8n + OpenRouter LLMs. Source: `AGENTS.md`, `AI_CONTEXT.md`.
- **Active users:** **29** (`SELECT COUNT(*) FROM users` on prod Supabase, 2026-07-02).
- **Active jobs:** **297** of **1,036** total jobs (`is_active = true AND (closed_at IS NULL OR closed_at > NOW())`; source: prod query).
- **Active tenders:** **0** (`SELECT COUNT(*) FROM tenders`; source: prod query). **127** procurement sources seeded; **147** companies.
- **Revenue / tier state:** **29** subscriptions — **27** `free` active, **1** `starter` active, **1** `super_standard` active (`subscriptions` table). **1** completed payment (`payments.status = 'completed'`).
- **CVs uploaded:** **25** (`cvs` table). **166** stored job matches (`matches` table).
- **Top three known bugs (cited):**
  1. **Tender pipeline produces zero tenders** — `tenders` count = 0; both `tender_ingestion_runs` rows have `status = 'failed'` (prod query). n8n workflow `ivko8bLBx169xJD7` calls `POST /api/v1/admin/tenders/ingest-pipeline` daily (`infra/n8n/tender_scraper_daily.json`).
  2. **Institution / placement / apprenticeship routers not wired in `main.py`** — `institutions.py`, `institution_portal.py`, `placements.py`, `apprenticeships.py`, `admin_institutions.py`, `employer_cohorts.py`, `admin_seo.py` define `APIRouter` but are absent from `apps/backend/main.py`; backend tests return 404 (`tests/test_institutions.py`: 6 failed locally).
  3. **Migration ledger drift** — repo has **153** SQL files (highest prefix **159**); prod `supabase_migrations.schema_migrations` has **102** applied rows, latest name `138_match_jobs_power_semantic_with_hidden_employer`. Migrations **139–159** exist in repo but are **not** in prod ledger (e.g. `140_add_jobs_dedupe_key.sql`, `153_notification_queue.sql`, `158_universities_and_student_profile.sql`). Prefix collisions remain: **063**, **074**, **122** (`ls … | uniq -d`).
- **Top three next actions:**
  1. **P0:** Debug and fix tender ingest pipeline; smoke `tender_scraper_daily.json` → verify `tenders` > 0 (`admin_tenders.py`, migration `133_tender_ingestion_runs.sql`).
  2. **P0:** Register missing routers in `apps/backend/main.py` (institutions wave) or gate tests until wired.
  3. **P1:** Apply pending migrations 139–159 to prod with ledger reconciliation per `docs/MIGRATION_RENUMBER_2026_06.md` and `docs/migrations.md`.

---

## 2. System topology

### Components

| Layer | Technology | Domain / URL | Source |
| --- | --- | --- | --- |
| **Frontend** | Next.js 14 App Router | `https://zedapply.com`, `https://www.zedapply.com` | `apps/frontend` |
| **Frontend hosting** | Vercel (region `cdg1`) | Preview: `https://zed-cv.vercel.app`, `https://zedcv.vercel.app` (CORS in `main.py`) | `apps/frontend/vercel.json` |
| **Backend API** | FastAPI in Docker | `https://api.zedapply.com` | `apps/backend` |
| **Backend hosting** | Oracle Cloud VM, Docker Compose | `~/n8n-docker/` on OCI (per `DEPLOY.md`, `AGENTS.md`) | `DEPLOY.md` |
| **Database** | Supabase Postgres + pgvector | `https://<SUPABASE_PROJECT_REF>.supabase.co` | `infra/supabase/migrations/` |
| **Automation** | n8n | `https://automation.vergeo.company` | `infra/n8n/*.json` |
| **Job scraper workflow** | n8n ID `rsgZLi6UAcC3lXvu` | Every 12h | `infra/n8n/job_scraper.json` |
| **Tender scraper workflow** | n8n ID **`ivko8bLBx169xJD7`** | Daily 06:00 cron | `infra/n8n/tender_scraper_daily.json` |
| **WhatsApp** | WAHA (NOWEB engine) | Internal: `waha_api_url` default `http://localhost:3001` | `app/services/whatsapp.py`, `main.py` startup |
| **Payments** | Lenco (mobile money) + DPO Pay (cards) | Webhooks: `/api/v1/webhooks/lenco`, `/api/v1/webhooks/dpo` | `app/api/v1/webhooks.py`, `app/api/v1/subscription.py` |
| **LLM (chat/parse)** | OpenRouter | Default `google/gemini-2.5-flash`; premium `google/gemini-2.5-pro` | `app/core/config.py` (`llm_model`, `llm_model_premium`) |
| **Embeddings** | Google `gemini-embedding-001` (768 dim) or OpenRouter embed path | `EMBEDDING_MODEL` invariant | `app/core/config.py`, migration `007` |
| **Email** | Resend | From `info@vergeo.company` | `resend_from_email` in config |
| **Observability** | Sentry | Optional via `SENTRY_DSN` | `main.py` lines 276–288 |

### ASCII flow diagram

```
┌─────────────┐     HTTPS      ┌──────────────────┐     REST/JWT    ┌─────────────────┐
│  Job seeker │ ──────────────► │ zedapply.com     │ ──────────────► │ api.zedapply.com│
│  Employer   │   (Vercel)     │ Next.js 14       │                 │ FastAPI Docker  │
└─────────────┘                └──────────────────┘                 └────────┬────────┘
                                                                              │
         ┌────────────────────────────────────────────────────────────────────┼────────────────────────┐
         │                                                                    │                        │
         ▼                                                                    ▼                        ▼
┌─────────────────┐                                              ┌──────────────────┐    ┌─────────────────┐
│ automation.     │  cron: scrape / digest / heartbeat           │ Supabase Postgres│    │ WAHA WhatsApp   │
│ vergeo.company  │ ───────────────────────────────────────────► │ + pgvector HNSW  │    │ OTP + digests   │
│ (n8n)           │  POST /jobs/ingest, /admin/*                 │ <SUPABASE_PROJECT_REF>│  │ NOWEB session   │
└─────────────────┘                                              └──────────────────┘    └─────────────────┘
         │                                                                    │
         │ OpenRouter (gemini-2.5-flash)                                      │ Storage buckets
         ▼                                                                    ▼
┌─────────────────┐                                              ┌──────────────────┐
│ LLM parse/enrich│                                              │ cv-photos,       │
│ job_extractor   │                                              │ tenders, logos…  │
└─────────────────┘                                              └──────────────────┘

Payments: User ──► Lenco / DPO Pay ──► webhook ──► subscriptions tier upgrade (ngwee)
```

---

## 3. Codebase inventory

Commands run from repo root on 2026-07-02:

```bash
$ git log -1 --format='%H %ci %s'
db773d392f60cbe9e8382e05ae910b5e7e3a51c0 2026-06-25 16:31:25 +0200 Cursor/wave4b student onboarding u2 (#403)

$ git log --oneline | wc -l
622

$ find apps/backend -name '*.py' | wc -l
500

$ find apps/frontend/src -name '*.tsx' -o -name '*.ts' | wc -l
600

$ find infra/supabase/migrations -name '*.sql' | wc -l
153

$ grep -rn 'TODO\|FIXME\|XXX' apps --include='*.py' --include='*.ts' --include='*.tsx' | wc -l
7   # includes phone-placeholder "XXXX" strings, not all actionable TODOs

$ grep -rn '\bTODO\b\|\bFIXME\b' apps --include='*.py' --include='*.ts' --include='*.tsx' | wc -l
1
```

**Top TODO/FIXME hits (real actionable):**

```
apps/frontend/src/features/admin/jobs/JobCreateWizard.tsx:89:
  // TODO(PR4): emit "admin_job_wizard_started" on mount and
```

**Migration prefix collisions (repo):**

```
063  → 063_trusted_devices_and_sensitive_actions.sql, 063_seed_legal_docs.sql
074  → 074_billing_email_log.sql, 074_cv_generations_match_link.sql
122  → 122_add_tenders_and_business_profiles.sql, 122_admin_scraper_upgrades.sql
```

---

## 4. API surface

All routers are mounted under prefix **`/api/v1`** unless noted. Order matches `apps/backend/main.py` `create_app()`.

| # | Router module | Route prefix (on router) | Summary |
| --- | --- | --- | --- |
| 1 | `auth` | `/auth` | OTP via email/WhatsApp and trusted-device login (`auth.py` docstring) |
| 2 | `jobs` | `/jobs` | Job listing, ingest, search, admin ops (`jobs.py`) |
| 3 | `internships` | `/internships` | Active jobs with `employment_type='internship'` (`internships.py`) |
| 4 | `tenders` | `/tenders` | List, matches, detail, ingest (`tenders.py`) |
| 5 | `business_profile` | `/business-profile` | One business profile per user for tender matching (`business_profile.py`) |
| 6 | `student_verification` | `/me/student-verification` | Student ID upload + verification status (`student_verification.py`) |
| 7 | `admin_student_verifications` | `/admin/student-verifications` | Admin review queue for student IDs |
| 8 | `companies` | `/companies` | Public paginated company list (`companies.py`) |
| 9 | `universities` | `/universities` | Public university directory (`universities.py`) |
| 10 | `student_profile` | `/me/student-profile` | Student onboarding profile GET/PATCH (`student_profile.py`) |
| 11 | `procurement_sources` | `/procurement-sources` | Tender-issuing organisations list (`procurement_sources.py`) |
| 12 | `admin_companies` | `/admin` | CSV import for companies + procurement sources |
| 13 | `admin_tenders` | `/admin` | Tender CSV import + ingest pipeline |
| 14 | `job_cover_letter` | `/jobs` | Job-scoped cover letter generation |
| 15 | `matches` | `/matches` | Matching routes — refresh, list, cron tick (`matches.py`) |
| 16 | `match_cards` | *(none)* | Forwardable match cards + referral attribution (`match_cards.py`) |
| 17 | `match_cover_letter` | `/matches` | Match-scoped cover letter generation/versioning |
| 18 | `push` | `/push` | Web Push subscription routes |
| 19 | `cv` | `/cv` | CV upload, analysis, generation (`cv.py`) |
| 20 | `cv_templates` | *(none)* | CV template preferences + photo upload (PR W) |
| 21 | `profile` | `/profile` | User profile routes |
| 22 | `subscription` | `/subscription` | Subscription and payment routes |
| 23 | `boosters` | `/boosters` | Match credit booster SKUs |
| 24 | `cover_letter` | `/cover-letter` | Cover letter generation (Professional tier) |
| 25 | `admin` | `/admin` | Superadmin-only admin routes (`admin.py`) |
| 26 | `admin_skills` | `/admin/skills` | Skill dictionary merge/approve |
| 27 | `admin_companies_export` | `/admin/export` | CSV export of companies from jobs |
| 28 | `admin_ingest` | `/admin` | Cron endpoints (digest, match batch) via ingest key |
| 29 | `admin_automation` | `/admin/automation` | Automation monitoring |
| 30 | `admin_growth` | `/admin/growth` | Growth automation cron targets |
| 31 | `admin_notifications` | `/admin/notifications` | Broadcast compose + dispatch |
| 32 | `admin_whatsapp` | `/admin/whatsapp` | WhatsApp queue monitoring/drain |
| 33 | `admin_referrals` | `/admin/referrals` | Admin referral stats |
| 34 | `admin_review_jobs` | `/admin` | Job review queue (Track 4e) |
| 35 | `admin_review_jobs_bulk` | `/admin` | Bulk review queue actions |
| 36 | `admin_scrape` | *(mounted at `/api/v1/admin/scrape-targets`)* | Scrape target CRUD + trigger |
| 37 | `interview_prep` | `/interview-prep` | Interview prep stub + generate |
| 38 | `bwana_interview_routes` | `/interview` | Mock interview + aptitude (Super Standard) |
| 39 | `bwana` | `/bwana` | Bwana career assistant chat API |
| 40 | `admin_bwana` | `/admin/bwana` | Bwana platform config + escalation smoke |
| 41 | `me` | `/me` | Data-subject-rights (export/delete) |
| 42 | `contact` | `/contact` | Contact form → email to operator |
| 43 | `stats` | `/stats` | Public aggregate counters (home page) |
| 44 | `preferences` | `/preferences` | Job-search preferences |
| 45 | `users` | `/users` | Account preferences, settings |
| 46 | `notifications` | `/notifications` | In-app notification inbox |
| 47 | `employers` | `/employers` | Employer portal B2B search + billing |
| 48 | `employer_jobs` | `/employers/jobs` | Pay-per-post job listings |
| 49 | `employer_shortlist` | `/employers` | Shortlist credits + candidate unlocks |
| 50 | `webhooks` | `/webhooks` | WAHA WhatsApp + DPO Pay + Lenco |
| 51 | `intake` | `/intake` | Inbound CV via email/WhatsApp (F6) |
| 52 | `whatsapp_scraper_webhook` | `/whatsapp` | WAHA channel job scraping webhook |
| 53 | `analytics` | `/analytics` | Client analytics events |
| 54 | `legal.public_router` | `/legal` | Public legal docs |
| 55 | `legal.admin_router` | `/admin/legal` | Admin legal doc editor |
| 56 | `tier_config_routes.public_router` | `/tiers` | Public pricing catalog |
| 57 | `tier_config_routes.admin_router` | `/admin/tier-config` | Superadmin tier config |
| 58 | `tier_config_routes.admin_tiers_router` | `/admin/tiers` | Tier management |
| 59 | `faqs_routes.public_router` | `/faqs` | Public FAQs |
| 60 | `faqs_routes.admin_router` | `/admin/faqs` | Admin FAQs editor |
| 61 | `health` | `/health` | Public health probe (no auth) |

### Routers defined but NOT registered in `main.py` (gap)

These modules contain `APIRouter` but have **no** `include_router` in `main.py` (verified 2026-07-02):

| Module | Intended prefix | Impact |
| --- | --- | --- |
| `institutions` | `/institutions` | Public institution list → **404** |
| `institution_portal` | `/institutions/me` | Institution admin dashboard → **404** |
| `admin_institutions` | `/admin/institutions` | Admin CRUD → **404** |
| `placements` | `/placements` | Apprenticeship/internship feeds → **404** |
| `apprenticeships` | `/apprenticeships` | Separate apprenticeship feed → **404** |
| `employer_cohorts` | `/employers/cohorts` | Employer cohort integration → **404** |
| `admin_seo` | `/admin/seo` | GSC monitoring → **404** |
| `referrals` | `/referrals` | **Imported in `main.py` but never `include_router`** → public referral click tracking **404** |

Contract source of truth: `docs/openapi.yaml` (may drift — CI guard added in PR #384 per git log).

### Rate-limit patterns

- **Global default:** `200/minute` per IP (`app/core/rate_limit.py`, slowapi `Limiter`).
- **Storage:** Redis if `REDIS_URL` set; else in-memory (resets on container recreate).
- **Per-route examples:**
  - `auth.py`: OTP request `3/minute`, verify `10/minute`, refresh `30/minute`
  - `cv.py`: upload `5/minute`, generate endpoints `10–20/minute`
  - `contact.py`: `2/hour`
  - `subscription.py`: checkout `3/minute`, portal `10/minute`
  - `bwana.py`: chat `30/minute`
  - `me.py`: data export `1/hour` (per test docstring)

### Auth-decorator patterns

From `app/core/deps.py`:

| Dependency | Use |
| --- | --- |
| `get_current_user_id` | JWT Bearer → `sub` claim |
| `get_current_user` | Full user row + activity touch |
| `require_admin` | Role in `{admin, superadmin}` |
| `require_superadmin` | Role `superadmin` only |
| `require_admin_api_key_or_superadmin` | JWT superadmin OR `ADMIN_API_KEY` / `X-ADMIN-API-KEY` / ingest key fallback |
| `require_cron_api_key` | n8n cron routes (`INGEST_API_KEY` header) |
| `verify_tier_access` | Feature gating by subscription tier |

Production fail-fast: `assert_lenco_production_ready()` and `assert_webhook_secrets_production_ready()` in `create_app()` when `lenco_environment=production` (`lenco_startup.py`, `webhook_startup.py`).

---

## 5. Database state

### Queries run (prod Supabase, 2026-07-02)

**Table count:**

```sql
SELECT COUNT(*) FROM information_schema.tables
WHERE table_schema='public' AND table_type='BASE TABLE';
-- Result: 97
```

**Migration count vs repo files:**

| Metric | Value | Source |
| --- | --- | --- |
| SQL files in repo | **153** | `find infra/supabase/migrations -name '*.sql' \| wc -l` |
| Highest file prefix | **159** | `159_student_ids_storage_bucket.sql` |
| Applied rows in prod ledger | **102** | `SELECT COUNT(*) FROM supabase_migrations.schema_migrations` |
| Latest applied (by version) | `138_match_jobs_power_semantic_with_hidden_employer` | `ORDER BY version DESC LIMIT 1` |

**Drift:** Migrations **139–159** (18 files) exist in repo but are **not** in prod ledger. Examples: `140_add_jobs_dedupe_key.sql`, `146_credit_matches_atomic.sql`, `153_notification_queue.sql`, `158_universities_and_student_profile.sql`.

**Row counts (critical tables):**

| Table | Count |
| --- | ---: |
| `users` | 29 |
| `jobs` | 1,036 |
| `tenders` | **0** |
| `matches` | 166 |
| `companies` | 147 |
| `procurement_sources` | 127 |
| `subscriptions` | 29 |
| `business_profiles` | **0** |
| `tender_ingestion_runs` | 2 (both `status = 'failed'`) |
| `cvs` | 25 |
| `payments` (completed) | 1 |

**Active jobs definition used:**

```sql
SELECT COUNT(*) FROM jobs
WHERE is_active = true AND (closed_at IS NULL OR closed_at > NOW());
-- Result: 297
```

Note: `jobs.status` column does **not** exist (query error confirmed).

### RLS coverage

```sql
SELECT COUNT(*) FILTER (WHERE has_rls_policy = false) AS no_policy,
       COUNT(*) FILTER (WHERE has_rls_policy = true) AS has_policy
FROM (
  SELECT tablename,
         EXISTS(SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename=pg_tables.tablename) AS has_rls_policy
  FROM pg_tables WHERE schemaname='public'
) t;
-- no_policy: 34, has_policy: 63
```

**Tables with RLS enabled but no policies** (service-role-only by convention; backend uses service_role key which bypasses RLS):

`admin_notification_campaigns`, `admin_notification_recipients`, `ai_cache`, `apply_url_backfill_log`, `aptitude_question_bank`, `automation_metrics`, `billing_email_log`, `bwana_escalation_log`, `bwana_event_log`, `bwana_platform_config`, `channel_publish_log`, `cohort_imports`, `cohort_members`, `content_posts`, `deletion_safety_allowlist`, `employer_cohort_requests`, `employer_shortlist_unlocks`, `employer_shortlist_wallets`, `employer_talent_shortlists`, `institution_cohorts`, `job_fingerprints`, `match_batch_runs`, `notification_attempts`, `notification_dead_letters`, `notification_failures`, `notification_queue`, `notification_receipts`, `placement_outcomes`, `referral_clicks`, `referral_config`, `seo_gsc_snapshots`, `tender_ingestion_runs`, `training_institutions`, `waha_health_snapshots`

### Vector indexes

```sql
SELECT indexname, tablename FROM pg_indexes
WHERE schemaname='public' AND indexdef ILIKE '%vector%';
```

| indexname | tablename |
| --- | --- |
| `idx_cvs_embedding_hnsw` | `cvs` |
| `idx_jobs_embedding` | `jobs` |
| `idx_skills_embedding_hnsw` | `skills` |
| `idx_tender_embeddings_vector` | `tender_embeddings` |

Embedding invariant: **768 dimensions**, model **`gemini-embedding-001`** (`AGENTS.md` §2).

### Known drift-risk pairs (from repo docs)

| Risk | Evidence | Status |
| --- | --- | --- |
| Migration prefix collisions | `063`, `074`, `122` duplicates; `scripts/check_migration_collisions.sh` | **Open** — CI only checks touched prefixes (`.github/workflows/migration-guard.yml`) |
| Ledger vs file numbering | Prod at 138; repo through 159 | **Open** — 21 migrations unapplied |
| Semantic scoring regression | `AUDIT_2026_06_24.md` C1 | **Mitigated** — `137_fix_semantic_scoring_scale.sql` + `138_match_jobs_power_semantic_with_hidden_employer.sql` applied to prod (ledger confirms) |
| `jobs.dedupe_key` column | Referenced in `107_dedupe_key_trigger`; `140_add_jobs_dedupe_key.sql` not applied | **At risk** until migration 140 applied |
| n8n Supabase key env names | `SUPABASE_SERVICE_ROLE_KEY` vs `SUPABASE_ZEDCV_SERVICE_KEY` | Documented drift — `infra/n8n/README.md` §148 |
| OpenAPI ↔ routes | Fixed in PR #384 (`fix(openapi): Stage 4`) | Partially resolved; maintain on new endpoints |
| DEPLOY.md stale AI stack | Still mentions `text-embedding-004` / Flash 2.0 | Doc drift only (`DEPLOY.md` lines 21–22) |

---

## 6. Frontend state

| Metric | Value | Command / source |
| --- | --- | --- |
| App Router pages | **89** | `find apps/frontend/src/app -name 'page.tsx' -o -name 'page.ts' \| wc -l` |
| Components (`src/components`) | **164** | `find … -name '*.tsx' -o -name '*.ts' \| wc -l` |
| TypeScript strict mode | **enabled** | `"strict": true` in `apps/frontend/tsconfig.json` |
| Vercel config | Region `cdg1`, `npm run build` | `apps/frontend/vercel.json` |
| Package name | `zed-apply-frontend@0.1.0` | `apps/frontend/package.json` |

### `npm run build` (after `npm ci`)

**Result: PASS** (exit 0, 2026-07-02). Last lines:

```
├ ƒ /tenders                                   8.21 kB         126 kB
├ ƒ /tenders/[id]                              6.7 kB          110 kB
├ ƒ /tenders/matches                           7.47 kB         125 kB
└ ○ /terms                                     206 B          90.9 kB
+ First Load JS shared by all                  90.7 kB

○  (Static)   prerendered as static content
●  (SSG)      prerendered as static HTML
ƒ  (Dynamic)  server-rendered on demand
```

### Vercel project URL

Not pinned in repo config. Known URLs from backend CORS (`main.py`):

- Production: `https://zedapply.com`, `https://www.zedapply.com`
- Staging: `https://staging.zedapply.com`
- Legacy: `https://zed-cv.vercel.app`, `https://zedcv.vercel.app`
- Preview regex: `https://zed(?:-cv)?-[a-z0-9-]+-vergeo-projects.vercel.app`

### Dev gotcha (CSP)

Browser → local backend blocked unless `http://localhost:8000` added to `connect-src` in `apps/frontend/next.config.js` (`AGENTS.md` Cursor Cloud section).

---

## 7. Test coverage

### Backend

```bash
$ cd apps/backend && pytest --co -q | tail -1
1406 tests collected in 4.63s

$ GEMINI_API_KEY=fake-key OPENROUTER_API_KEY=fake-key python3 -m pytest tests/ -q
12 failed, 1394 passed, 321 warnings in 31.33s
```

**Failure cluster:** `tests/test_institutions.py` (6 tests, all 404 — routers not in `main.py`). Additional failures in other files (8 more) — run full log for details.

**CI expectation:** `.github/workflows/ci.yml` runs `pytest tests/` with fake keys on every push to `master`. CI uses `SUPABASE_URL: https://fake.supabase.co`.

### Frontend

```bash
$ cd apps/frontend && npm test
Test Files  2 failed | 86 passed (88)
     Tests  3 failed | 435 passed (438)
   Duration  31.76s
```

**Known failures (cited in `AGENTS.md`):**

- `apps/frontend/src/app/pricing/__tests__/layout.responsive.test.tsx` — Yearly toggle not rendered (missing `bwana.publicConfig()` mock)
- `apps/frontend/src/app/matches/__tests__/page.test.tsx` — expects `"· Unlimited"` text not found

**CI:** Runs `npm run test:coverage` with scoped thresholds unless commit message contains `[skip-coverage]` (`.github/workflows/ci.yml`).

---

## 8. Deployment state

| Item | Value |
| --- | --- |
| Master HEAD SHA | `db773d392f60cbe9e8382e05ae910b5e7e3a51c0` (short: `db773d3`) |
| Release tags | **None** in repo (`git tag -l` empty) |
| Commits ahead of tag | N/A (no tags) |
| Docker image size | **Not available locally** (`docker images n8n-docker-zedcv-backend` — no image on audit VM) |
| OCI deploy ritual | `DEPLOY.md` — rebuild with `docker compose build zedcv-backend && docker compose up -d --force-recreate zedcv-backend` |
| Env reload gotcha | `docker compose restart` does **not** re-read `.env`; use `up -d --force-recreate` (`AGENTS.md` §3.5) |

### Vercel deploy timestamp

Not stored in repo. Check Vercel dashboard for `zed-apply-frontend` project.

---

## 9. Automation & background jobs

### n8n workflow exports (`infra/n8n/*.json`)

| File | Cron / schedule | Description |
| --- | --- | --- |
| `heartbeat_workflow.json` | Every **6 hours** | Supabase RPC heartbeat + API health check (mandatory free-tier keepalive) |
| `job_scraper.json` | Every **12 hours** | Scrape 4 Zambian job sites → OpenRouter LLM → `POST /jobs/ingest` (ID `rsgZLi6UAcC3lXvu`) |
| `tender_scraper_daily.json` | `0 6 * * *` | Daily tender ingest pipeline (ID **`ivko8bLBx169xJD7`**) |
| `match_cron_every_12h.json` | Every **12 hours** | Auto-match cron tick |
| `daily_digest_dual_channel.json` | `0 7 * * *` | Canonical 07:00 email + WhatsApp digest |
| `weekly_digest_dual_channel.json` | `0 8 * * 1` | Weekly digest (Monday 08:00) |
| `nightly_match_batch_02_00.json` | `0 0 * * *` | Nightly batch match |
| `deep_enrich_cron_6h.json` | Every **6 hours** | Deep enrich (deprecated — backend post-ingest preferred) |
| `scrape_targets_cron_hourly.json` | Every **1 hour** | Trigger scrape targets |
| `admin_notifications_dispatch.json` | Every **1 hour** | Dispatch scheduled admin broadcasts |
| `review_queue_alert_hourly.json` | Every **1 hour** | Review queue backlog alert |
| `whatsapp_queue_drain.json` | Every **1 minute** | Backup notification queue drain |
| `subscription_expiry_daily.json` | `0 3 * * *` | Downgrade expired subscriptions (pg_cron fallback) |
| `subscription_renewal_reminder.json` | `0 8 * * *` | Renewal reminder emails |
| `subscription_renewal_reminder_daily.json` | `0 8 * * *` | Duplicate renewal reminder export |
| `user_notifications_prune_weekly.json` | `0 3 * * 0` | Prune digest dedup rows > 90d |
| `user_retention_daily.json` | `0 10 * * *` | User retention campaigns |
| `referral_weekly_digest.json` | `0 11 * * 1` | Referral weekly digest |
| `growth_insights_content_daily.json` | `0 9 * * *` | Growth insights for social content |
| `behavioral_content_engine_v2.json` | `0 10 * * *` | Behavioral content engine |
| `behavioral_social_hooks_daily.json` | `0 9 * * *` | Social hooks generation |
| `content_factory_v1.json` | `0 8 * * *` | AI content factory → `content_posts` |
| `retention_engine_n8n.json` | `0 11 * * *` | Retention engine |
| `weekly_whatsapp_growth_loop.json` | `0 9 * * 0` | Sunday WhatsApp growth loop |
| `whatsapp_channel_auto_publish.json` | `*/5 * * * *` | Channel auto-publish every 5 min |
| `bwana_chat_pipeline.json` | Webhook-driven | Optional Bwana n8n routing (ID `TPDJ5S1HaRKZTdb1`) |
| `cv_email_intake.json` | IMAP trigger | Email CV → `POST /intake/cv` |
| `sentry_whatsapp_alert.json` | Webhook | Sentry → operator WhatsApp |
| `error_handler.json` | Sub-workflow | Central error handler for crons |
| `daily_digest_workflow.json` | `0 7 * * *` | **Orphan** — deactivate per README |
| `notification_digest_every_24h.json` | Every 24h | **Legacy duplicate** — deactivated 2026-06-24 |

Live inventory: `infra/n8n/README.md`.

### Backend startup background tasks (`main.py` `@application.on_event("startup")`)

| Task | Interval / trigger | Source |
| --- | --- | --- |
| WAHA session bootstrap | Once at startup (45s timeout) | `ensure_session_started("default")` |
| WhatsApp scrape channels bootstrap | Once at startup | `bootstrap_scrape_channels()` |
| Notification queue loop | Every **60s** | `process_pending_notifications(limit=50)` |
| WAHA health loop | Every **300s** (after 30s delay) | `run_waha_health_check()` |

### Other async / BackgroundTasks usage

| Location | Pattern |
| --- | --- |
| `auth.py` | `BackgroundTasks` — welcome email after OTP verify |
| `cv.py` | `BackgroundTasks` — post-upload processing |
| `matches.py` | `BackgroundTasks` — match refresh side effects |
| `admin_ingest.py` | `BackgroundTasks` — post-ingest deep enrich tick |
| `admin_tenders.py` | `BackgroundTasks` — tender pipeline stages |

Grep: `BackgroundTasks` in `apps/backend/app/api/v1/{auth,cv,matches,admin_ingest,admin_tenders}.py`; `asyncio.create_task` in `main.py` only.

---

## 10. Third-party integrations

### OpenRouter

| Setting | Default | File |
| --- | --- | --- |
| `llm_model` | `google/gemini-2.5-flash` | `app/core/config.py:39` |
| `llm_model_premium` | `google/gemini-2.5-pro` | `app/core/config.py:47` |
| `openrouter_vision_model` | `google/gemini-2.5-flash` | `app/core/config.py:113` |
| `embedding_via_openrouter` | optional path for `google/gemini-embedding-001` | `config.py:31` |

**Referenced in:** `app/services/gemini_direct.py`, `app execution_helpers.py`, `cv_parser.py`, `cv_generator.py`, `deep_enrich.py`, `job_extractor.py`, `whatsapp_classifier.py`, n8n `job_scraper.json` (OpenRouter HTTP node).

**Budget guards:** `llm_daily_spend_cap_usd`, `llm_daily_token_cap` (default 0 = disabled).

### WAHA (WhatsApp)

| Item | Detail |
| --- | --- |
| Engine | NOWEB (`AGENTS.md` §3.3) |
| Session bootstrap (startup) | `main.py` → `ensure_session_started("default")` |
| Manual recovery | `POST /api/v1/admin/waha/bootstrap-session` (`admin.py:629`) |
| Health | `GET /api/v1/health` → `waha` field (`health.py`) |
| OTP delivery | `auth.py` → WAHA `/api/sendText` |
| Webhook (user commands) | `POST /api/v1/webhooks/whatsapp` — requires `WAHA_WEBHOOK_SECRET` header in prod |
| Scraper webhook | `POST /api/v1/whatsapp/...` via `whatsapp_scraper_webhook.py` — `WHATSAPP_SCRAPER_WEBHOOK_TOKEN` |
| Dashboard (prod) | `https://waha.vergeo.company` (`AGENTS.md` §3.3) |

### Lenco

| Item | Detail |
| --- | --- |
| Sandbox detection | `lenco_environment != "production"` → skip fail-fast (`lenco_startup.py:9`) |
| Sandbox default URL | `https://sandbox.lenco.co/access/v2` (`config.py:82`) |
| Production checks | Requires `lenco_verify_signatures=true`, `lenco_webhook_secret`, API + public keys |
| Webhook | `POST /api/v1/webhooks/lenco` with HMAC (`lenco_verify_signatures`) |

### DPO Pay

| Item | Detail |
| --- | --- |
| API URL | `https://secure.3gdirectpay.com/API/v6/` |
| Webhook | `POST /api/v1/webhooks/dpo` |
| HMAC | Optional via `dpo_pay_webhook_secret` (empty = disabled, relies on CompanyToken verify) |
| Production | No separate fail-fast module; Lenco prod flag triggers webhook secret checks for WAHA |

### Supabase Storage buckets

| Bucket | Public | Size limit | allowed_mime_types | Migration |
| --- | --- | --- | --- | --- |
| `cv-photos` | false | 5 MB | `image/jpeg`, `image/png`, `image/webp` | `128_cv_template_preferences.sql` |
| `tenders` | true | 20 MB | `application/pdf` | `130_tenders_bucket.sql` |
| `tender-docs` | false | 25 MB | `application/pdf` | `131_tender_docs_bucket.sql` |
| `company-logos` | true | 2 MB | `image/jpeg`, `image/png`, `image/webp`, `image/svg+xml` | `143_company_logos_and_contact_quota.sql` |
| `student-ids` | false | 5 MB | `image/jpeg`, `image/png`, `image/webp` | `159_student_ids_storage_bucket.sql` |

Note: migration **159** not yet applied to prod ledger.

---

## 11. Known bugs & recent incidents

### GitHub issues

`gh` CLI not authenticated/available in audit environment — no live issue list. Use GitHub UI for open issues.

### Recent fix commits (`git log --grep='fix\|bug' -n 20`)

```
db773d3 Cursor/wave4b student onboarding u2 (#403)
5da17e4 fix(security): critical bugs in cohort PII, invites, prune, and queue (#400)
32ad59e fix(migrations): renumber notification queue 150 → 153 to resolve prefix collision (#399)
beba7f0 fix(reliability): Stage 5 — atomic match credit, notification retry, billing fallback (#388)
9771880 fix(seo): Wave 1 critical SEO — canonical, SSR, robots, sitemaps, match OG (#389)
ae9d54a fix(openapi): Stage 4 — route↔spec CI guard + backfill missing endpoints (#384)
469e0ea fix(migrations): renumber company logos migration to 143 (prefix collision)
c99806e fix(employer): atomic contact quota reserve via Postgres RPC (migration 139)
eb87483 fix(seo): Agent 1 Wave 1 — canonical URLs, company SSR, robots cleanup (#387)
2cbf0c8 fix(n8n): Stage 3 workflow fixes — scrape targets, dedup, retries, error handler (#382)
3785812 fix(backend): force HTTP/1.1 + retry Supabase reads to survive Oracle NAT drops (#371)
9f58b7f fix(db): restore hidden-employer filter + search_path lost when 137 reverted to 060 body (#369)
5142669 fix(employer): pending contact requests no longer mislabeled as "unavailable" (#366)
8aa89e4 fix(tenders): repair broken tenders flow — auth 404 on sign-in gate + "Invalid Date" match cards (#365)
eae043a fix(matches): forward min_score=0 on refresh so 35–49 matches aren't hidden (#364)
90b84d6 fix(db): renumber duplicate 061 migration (→137) so the semantic-scoring fix actually applies (#363)
```

### Documented issues (repo files)

| Source | Finding |
| --- | --- |
| `AUDIT_2026_06_24.md` | C1 semantic scoring — **addressed** by migrations 137/138 (now in prod ledger) |
| `AUDIT_2026_06_24.md` | C2 migration collisions 061/063/074/122 — **partially open** (063/074/122 remain) |
| `AUDIT_2026_06_24.md` | C3 `is_admin()` undefined in 132 — verify if fixed in later migration |
| `AUDIT_2026_06_24.md` | C4 webhooks fail-open when secrets unset in non-production | Still by design in dev |
| `AGENTS.md` §3.1 | "CORS error" usually masked 500 from backend exception | Operational |
| `AGENTS.md` §3.3 | WAHA session not WORKING → OTP 503 | Operational |
| `AGENTS.md` §3.8 | Resend unverified domain → email OTP 503 | Operational |
| `TODO.md` | P0 items: Lenco prod smoke, WAHA WORKING, Resend verify, pending migrations | Launch checklist |
| Prod query 2026-07-02 | **0 tenders**, **2 failed** `tender_ingestion_runs` | **Active P0** |
| Prod query 2026-07-02 | **0 business_profiles** | Activation gap |
| `main.py` gap | Institutions + referrals routers not mounted | **Active P0** for Wave 4b |
| Frontend tests | 3 failing (pricing + matches) | CI red on master per `AGENTS.md` |

### Sentry

Configured via `SENTRY_DSN` / `SENTRY_ENVIRONMENT` (`config.py`). n8n `sentry_whatsapp_alert.json` forwards alerts to operator WhatsApp. No live Sentry query in this audit.

---

## 12. Tech debt & code smells

### TODO density

Only **1** real `TODO`/`FIXME` in app code (`JobCreateWizard.tsx:89`). Phone placeholder strings match `XXX` grep pattern — not actionable debt.

### `except: pass` occurrences

**2** in test fixtures only (not production):

- `apps/backend/tests/test_admin_jobs_update.py:288-289`
- `apps/backend/tests/test_admin_jobs.py:350-351`

### Large files (>800 lines) — top 10

| Lines | File |
| ---: | --- |
| 3394 | `apps/frontend/src/lib/api.ts` |
| 2438 | `apps/backend/app/api/v1/admin.py` |
| 1361 | `apps/backend/app/api/v1/jobs.py` |
| 1243 | `apps/backend/app/api/v1/cv.py` |
| 1184 | `apps/backend/tests/test_jobs.py` |
| 1038 | `apps/backend/app/api/v1/matches.py` |
| 1034 | `apps/frontend/src/lib/__tests__/api.test.ts` |
| 964 | `apps/frontend/src/app/matches/MatchesPageClient.tsx` |
| 947 | `apps/backend/app/services/deep_enrich.py` |
| 936 | `apps/backend/app/services/cv_generator.py` |

Repo rule: keep files under **300 lines** (`.cursorrules`) — several core modules violate this.

### Duplicate dependency versions

`requirements.txt` pins single versions (no duplicates):

```
fastapi==0.111.0
pydantic==2.7.4
pydantic-settings==2.3.4
```

`package.json`: `next@14.2.4`, `react@^18.3.1` — no duplicate entries in manifest (lockfile not audited for dedup).

### Other smells

- **`referrals` imported but not mounted** in `main.py` (lines 160 vs 171)
- **`api.ts` monolith** (3394 lines) — frontend API client debt
- **Migration numbering** uses both sequential (`NNN_name.sql`) and timestamp versions in prod ledger — reconciliation scripts in `docs/MIGRATION_RENUMBER_2026_06.md`

---

## 13. Feature completeness scorecard

| Feature | Status | Justification |
| --- | --- | --- |
| Auth (OTP) | **Green** | `auth.py` WhatsApp + email OTP; hashed storage (migration `017`); prod 29 users |
| Job scraping & ingest | **Green** | n8n `job_scraper.json` active; 1036 jobs in DB |
| Tender scraping & ingest | **Red** | 0 tenders; 2 failed ingestion runs; pipeline endpoint exists but failing |
| Job matching (embeddings) | **Green** | 166 matches; RPC `match_jobs_for_user` at migration 138; HNSW indexes present |
| Tender matching (embeddings) | **Red** | No tender rows to match; `tender_embeddings` index exists but unused |
| CV generation | **Green** | `cv.py`, `cv_generator.py`; 25 CVs stored |
| CV templates + photo (PR W) | **Yellow** | Routes in `cv_templates.py`; bucket migration 128; prod user columns depend on applied migrations |
| Cover letter generation | **Green** | `cover_letter.py`, `match_cover_letter.py`, `job_cover_letter.py` |
| Payments (Lenco + DPO Pay) | **Yellow** | Webhooks wired; 1 completed payment; Lenco prod smoke pending (`TODO.md` P0) |
| Employer portal | **Yellow** | `employers.py` mounted; 147 companies; limited prod usage |
| Admin review queue | **Green** | `admin_review_jobs.py`; Track 4e bulk actions |
| WhatsApp digest | **Green** | `daily_digest_dual_channel.json` + backend `daily_digest.py` |
| WhatsApp reply handling | **Green** | `webhooks.py` user command handler; `whatsapp_reply_max_index=5` |
| Referrals | **Yellow** | DB tables + `admin_referrals` mounted; **public `/referrals` router not mounted** |
| Legal / consent | **Green** | `legal.py`, migrations `019`, `072`; consent_log RLS |
| Business profile (tenders) | **Red** | 0 rows in `business_profiles`; UI at `/settings/business-profile` exists |
| Admin data ingest UI | **Green** | Admin job wizard, CSV imports for companies/tenders |

---

## 14. Environmental config

All variables from `apps/backend/app/core/config.py` (`Settings` class). **Values not shown.**

### App / debug

| Variable | Description |
| --- | --- |
| `APP_NAME` | API title (default "Zed CV API") |
| `APP_VERSION` | Version string |
| `DEBUG` | Enables `/docs`, `/redoc`, test error route |

### Database (Supabase)

| Variable | Description |
| --- | --- |
| `SUPABASE_URL` | Supabase project URL (**required**) |
| `SUPABASE_KEY` | Service role key for backend (**required**) |

### AI — embeddings

| Variable | Description |
| --- | --- |
| `GEMINI_API_KEY` | Google AI Studio key for embeddings (required unless OpenRouter embed path) |
| `EMBEDDING_MODEL` | Default `gemini-embedding-001` |
| `EMBEDDING_DIMENSIONS` | Default 768 |
| `EMBEDDING_VIA_OPENROUTER` | Route embeds via OpenRouter |

### AI — LLM (OpenRouter)

| Variable | Description |
| --- | --- |
| `OPENROUTER_API_KEY` | OpenRouter API key |
| `OPENROUTER_BASE_URL` | Default `https://openrouter.ai/api/v1` |
| `LLM_MODEL` | Default `google/gemini-2.5-flash` |
| `LLM_MODEL_PREMIUM` | Default `google/gemini-2.5-pro` for paid-tier CV/cover letter |
| `LLM_PROVIDER_BATCH` | `gemini_direct` or `openrouter` for batch/cron LLM |
| `CV_VISION_OCR_ENABLED` | Image-scanned PDF fallback via vision model |
| `LLM_DAILY_SPEND_CAP_USD` | Daily USD cap (0=disabled) |
| `LLM_DAILY_TOKEN_CAP` | Daily token cap (0=disabled) |
| `OPENROUTER_VISION_MODEL` | Vision model for OCR path |

### Payments

| Variable | Description |
| --- | --- |
| `DPO_PAY_COMPANY_TOKEN` | DPO merchant company token |
| `DPO_PAY_SERVICE_TYPE` | DPO service type |
| `DPO_PAY_API_URL` | DPO API endpoint |
| `DPO_PAY_WEBHOOK_SECRET` | Optional HMAC for DPO webhooks |
| `LENCO_API_KEY` | Lenco API key |
| `LENCO_PUBLIC_KEY` | Lenco public key |
| `LENCO_ENVIRONMENT` | `sandbox` or `production` |
| `LENCO_VERIFY_SIGNATURES` | Reject unsigned Lenco webhooks |
| `LENCO_WEBHOOK_SECRET` | sha256(LENCO_API_KEY) for HMAC |
| `LENCO_API_URL` | Default sandbox v2 URL |

### WhatsApp (WAHA)

| Variable | Description |
| --- | --- |
| `WAHA_API_URL` | WAHA base URL |
| `WAHA_API_KEY` | WAHA API key |
| `WAHA_WEBHOOK_SECRET` | Validates inbound WAHA webhooks |
| `WAHA_SESSION_NAME` | Session name (default `default`) |
| `WHATSAPP_CHANNEL_JOBS_ID` | Channel ID substring for job ingest |
| `WHATSAPP_JOBS_INGEST_ENABLED` | Enable channel → job_extractor ingest |
| `WHATSAPP_SCRAPE_CHANNELS` | Multi-channel scrape list |
| `WHATSAPP_SCRAPER_WEBHOOK_TOKEN` | Scraper webhook auth token |
| `ENABLE_ADMIN_WHATSAPP_ALERTS` | Admin ops alerts via WAHA |
| `ADMIN_ALERT_PHONE` | Operator alert phone (+260 E.164) |
| `BWANA_ESCALATION_PHONE` | Bwana escalation phone |
| `BWANA_N8N_WEBHOOK_URL` | Optional n8n Bwana pipeline URL |

### Auth / JWT

| Variable | Description |
| --- | --- |
| `JWT_SECRET` | HS256 signing secret (**required**) |
| `JWT_ALGORITHM` | Default HS256 |
| `JWT_EXPIRE_MINUTES` | Access token TTL |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token TTL |
| `SUPERADMIN_PHONE` | Bootstrap superadmin phone |

### OTP

| Variable | Description |
| --- | --- |
| `OTP_COOLDOWN_SECONDS` | DI | Per-phone cooldown |
| `MAX_OTP_ATTEMPTS` | Max verify attempts |
| `OTP_CODE_LENGTH` | Digit count |
| `OTP_EXPIRE_MINUTES` | Code expiry |

### Matching / ingest

| Variable | Description |
| --- | --- |
| `MIN_MATCH_SCORE` | Default HTTP filter floor (50.0) |
| `INGEST_API_KEY` | Protects `POST /jobs/ingest` |
| `ADMIN_API_KEY` | Privileged admin/cron secret |
| `AGGREGATOR_DOMAINS_BLACKLIST` | Comma-separated ingest filter |
| `POST_INGEST_DEEP_ENRICH_ENABLED` | Backend post-ingest enrich tick |
| `POST_INGEST_DEEP_ENRICH_MAX_LIMIT` | Max jobs per ingest batch |
| `POST_INGEST_DEEP_ENRICH_INTER_JOB_DELAY_SEC` | Delay between enrich jobs |
| `DEEP_ENRICH_INTER_JOB_DELAY_SEC` | Cron enrich delay |

### Subscriptions / WhatsApp UX

| Variable | Description |
| --- | --- |
| `SUBSCRIPTION_PERIOD_DAYS` | Paid cycle length (30) |
| `SUBSCRIPTION_RENEWAL_REMINDER_DAYS` | Days before renewal email |
| `WHATSAPP_REPLY_MAX_INDEX` | Max job index for WA reply commands |

### Email (Resend)

| Variable | Description |
| --- | --- |
| `RESEND_API_KEY` | Resend API key |
| `RESEND_FROM_EMAIL` | Verified sender (vergeo.company) |
| `RESEND_DAILY_DIGEST_TEMPLATE_ID` | Template alias for digests |
| `CONTACT_EMAIL` | Contact form destination |
| `APP_URL` | Frontend URL for links |

### Google Search Console

| Variable | Description |
| --- | --- |
| `GSC_SERVICE_ACCOUNT_JSON` | Service account key JSON |
| `GSC_SITE_URL` | GSC property URL |

### Web Push (VAPID)

| Variable | Description |
| --- | --- |
| `VAPID_PRIVATE_KEY` | Backend signing key |
| `VAPID_PUBLIC_KEY` | Frontend public key |
| `VAPID_CLAIMS_EMAIL` | mailto: for JWT claims |

### Observability

| Variable | Description |
| --- | --- |
| `SENTRY_DSN` | Sentry project DSN |
| `SENTRY_ENVIRONMENT` | Environment tag |

### Growth automation

| Variable | Description |
| --- | --- |
| `WHATSAPP_PUBLISH_CHANNEL_ID` | Channel for auto-publish |
| `WHATSAPP_CHANNEL_PUBLISH_ENABLED` | Enable channel publishing |
| `FACEBOOK_GROUP_WEBHOOK_URL` | Facebook group webhook |
| `RETENTION_ENGINE_ENABLED` | Retention engine flag |
| `WEEKLY_GROWTH_LOOP_ENABLED` | Weekly growth loop |
| `BEHAVIORAL_CONTENT_AUTO_PUBLISH` | Auto-publish behavioral content |
| `CONTENT_FACTORY_DAILY_LIMIT` | Daily content cap |

### Rate limiting (not in Settings — env read directly)

| Variable | Description |
| --- | --- |
| `REDIS_URL` | Optional Redis for slowapi (`rate_limit.py`) |

---

## 15. Recommended next steps

Ranked backlog for the next engineering session.

### P0 — Blockers

| Title | Priority | Effort | Files | Rationale |
| --- | --- | --- | --- | --- |
| Fix tender ingest pipeline (0 tenders) | P0 | M | `admin_tenders.py`, `infra/n8n/tender_scraper_daily.json`, tender services | Prod: 0 tenders, 2 failed `tender_ingestion_runs`; n8n workflow `ivko8bLBx169xJD7` runs daily |
| Wire institutions + referrals routers | P0 | S | `apps/backend/main.py` | 6+ backend tests 404; Wave 4b student onboarding shipped code but routes not mounted |
| Apply migrations 139–159 to prod | P0 | M | `infra/supabase/migrations/140_*.sql` … `159_*.sql`, `docs/migrations.md` | Ledger at 138; repo at 159; blocks notification queue, dedupe_key, student-ids bucket |
| Resolve migration prefix collisions | P0 | S | Renumber `063`, `074`, `122` duplicates; `scripts/check_migration_collisions.sh`, CI workflow | Fresh `supabase db push` ambiguous; documented in `AUDIT_2026_06_24.md` |

### P1 — Important

| Title | Priority | Effort | Files | Rationale |
| --- | --- | --- | --- | --- |
| Business profile activation campaign | P1 | M | `business_profile.py`, `/settings/business-profile`, onboarding UX | 0 `business_profiles` despite 127 procurement sources |
| Fix frontend CI failures (3 tests) | P1 | S | `layout.responsive.test.tsx`, `page.test.tsx` (matches) | Master CI red per `AGENTS.md`; mock `bwana.publicConfig()` |
| Lenco production smoke | P1 | S | `docs/lenco_production_smoke_test.md`, OCI `.env` | `TODO.md` P0; payments yellow with 1 completed txn |
| Tender UX empty states | P1 | S | `apps/frontend/src/app/tenders/*` | Users see tender UI but DB empty — explain + link to business profile setup |
| Split `api.ts` monolith | P1 | L | `apps/frontend/src/lib/api.ts` | 3394 lines; maintainability debt |

### P2 — Nice-to-have

| Title | Priority | Effort | Files | Rationale |
| --- | --- | --- | --- | --- |
| Admin job wizard analytics TODO | P2 | S | `JobCreateWizard.tsx:89` | Only tracked TODO in codebase |
| Set `REDIS_URL` on OCI | P2 | S | OCI `.env`, Upstash | Rate limits reset on recreate without Redis (`rate_limit.py`) |
| Update DEPLOY.md AI stack prose | P2 | S | `DEPLOY.md` | Still references retired embedding/LLM models |
| Deactivate duplicate n8n workflows | P2 | S | n8n UI, `infra/n8n/README.md` | Heartbeat duplicate ID `Gun5al1RkCKPSlfW`; legacy digest workflows |
| Refactor `admin.py` (2438 lines) | P2 | L | Split into sub-routers | Exceeds 300-line repo guideline |

### Tender ingestion follow-up checklist

1. Inspect `tender_ingestion_runs` error payloads in Supabase (2 failed rows).
2. Verify n8n env: `ZED_API_URL`, `ZED_ADMIN_JWT` on `tender_scraper_daily.json` HTTP node.
3. Manual smoke: `POST /api/v1/admin/tenders/ingest-pipeline` with superadmin JWT.
4. Confirm procurement PDF fetch + `tender-docs` bucket (migration 131 applied?).
5. After first successful run, verify `tenders` count > 0 and tender match RPC (`136_match_tenders_return_card_fields.sql`).

### Business profile activation checklist

1. Seed or onboard first SME user via `/settings/business-profile`.
2. Link user to `procurement_sources` matching rules (migration `122`).
3. Run tender match after profiles exist.
4. Add empty-state CTA on `/tenders/matches` when `business_profiles` count is 0.

---

## Quick reference commands

```bash
# Backend dev
cd apps/backend && uvicorn main:app --reload --port 8000

# Backend tests (CI-style)
cd apps/backend && GEMINI_API_KEY=fake-key OPENROUTER_API_KEY=fake-key python3 -m pytest tests/ -q

# Frontend dev
cd apps/frontend && npm run dev

# Frontend build
cd apps/frontend && npm ci && npm run build

# Health check
curl -s https://api.zedapply.com/api/v1/health | jq .

# WAHA recovery
curl -X POST "https://api.zedapply.com/api/v1/admin/waha/bootstrap-session" \
  -H "Authorization: Bearer <superadmin_jwt>"

# Re-embed (only if embedding model changed)
curl -X POST "https://api.zedapply.com/api/v1/admin/re-embed?target=all" \
  -H "Authorization: Bearer <superadmin_jwt>"
```

## Key doc index

| Document | Purpose |
| --- | --- |
| `AGENTS.md` | Agent operating contract + failure modes |
| `AI_CONTEXT.md` | Full architecture |
| `CLAUDE.md` | Short project rules |
| `docs/openapi.yaml` | API contract (canonical) |
| `docs/RUNBOOK_INDEX.md` | Ops runbooks |
| `DEPLOY.md` | Deploy steps (OCI + Vercel) |
| `docs/staging.md` | Staging env matrix |
| `infra/n8n/README.md` | Workflow inventory + dedup rules |
| `AUDIT_2026_06_24.md` | Prior full audit (partially superseded by 137/138) |
| `TODO.md` | Launch checklist |

---

Report generated 2026-07-02T11:39:25Z from master commit db773d3. Read as canonical status; open a new Claude session and paste this file for full-context work.
