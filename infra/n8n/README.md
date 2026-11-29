# n8n workflow exports (ZedApply / Zed CV)

Sanitized JSON snapshots of production workflows on `https://automation.vergeo.company`. **Never commit API keys** — use n8n instance env vars and credentials.

## Workflow auto-sync (CI)

Pushing changes under `infra/n8n/` to `master` runs [`.github/workflows/n8n-sync.yml`](../../.github/workflows/n8n-sync.yml), which executes `import_workflows.py` against the live n8n instance.

### How it works

1. Merge a PR that changes `infra/n8n/*.json`.
2. GitHub Actions checks out the repo and runs `python3 infra/n8n/import_workflows.py`.
3. For each JSON file, the script matches workflows by `name`, then **PATCH**es existing workflows or **POST**s new ones via `/rest/workflows`.
4. If a file sets `"active_on_import": true`, the script **POST**s `/rest/workflows/{id}/activate` after import/update.
5. CI fails when any workflow sync errors; stdout ends with:
   `n8n sync: imported=N updated=M activated=K skipped=S errors=E`

### Add a new workflow

1. Export or author `<name>.json` in this directory (`nodes`, `connections`, `settings`, top-level `name`).
2. Set `"active_on_import": true` only when the workflow should be active in production after sync.
3. Open a PR; after merge, confirm the **n8n Sync** workflow succeeds.

### Test locally

```bash
N8N_URL=https://automation.vergeo.company \
N8N_API_KEY=<key-from-n8n-settings> \
python3 infra/n8n/import_workflows.py
```

Optional: `N8N_TIMEOUT_S` (default `60`).

### GitHub Actions secrets

In the repo: **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Example | Purpose |
| --- | --- | --- |
| `N8N_URL` | `https://automation.vergeo.company` | n8n base URL (no trailing slash) |
| `N8N_API_KEY` | _(from n8n Settings → API)_ | `X-N8N-API-KEY` for `/rest/workflows` |

Never commit the API key. Rotate it in n8n if leaked.

### `active_on_import`

Repo-only metadata (stripped before API calls). When `true`, CI activates the workflow after create/update so scheduled crons run without a manual n8n UI step.

## Live inventory (2026-06-03 audit)

| Workflow | n8n ID | Live active | Repo `recommendedActive` | Repo file |
| --- | --- | --- | --- | --- |
| Supabase Heartbeat | `qA4Zi46MAWx3gTTL` | Yes | Yes | `heartbeat_workflow.json` |
| Daily Digest (Email + WhatsApp) | `FPqbH9bEsvRtg9Ay` | Yes | Yes | `daily_digest_dual_channel.json` |
| Match Cron Every 12h | `bqBV6XNPu3z3Ikx5` | Yes | Yes | `match_cron_every_12h.json` |
| Notification Digest (Every 24h) | `MW5KETbBdrAOk04y` | **No (deactivated 2026-06-24)** | **No** | `notification_digest_every_24h.json` |
| Daily Match Digest (orphan) | `XAmpEqMqahFa6uOI` | Varies | **No** | `daily_digest_workflow.json` |
| Bwana Chat Pipeline | `TPDJ5S1HaRKZTdb1` | Yes | Yes | `bwana_chat_pipeline.json` |
| Job Scraper | `rsgZLi6UAcC3lXvu` | Yes | Yes | `job_scraper.json` |
| Deep Enrich Cron Every 6h | `9szi5Hx0EGCrDo8P` | **No (deactivated 2026-06-24)** | **No** | `deep_enrich_cron_6h.json` |
| Admin notifications dispatch (hourly) | _(import from repo)_ | No | Yes | `admin_notifications_dispatch.json` |
| Weekly Digest (Email + WhatsApp) | _(import from repo)_ | No | Yes | `weekly_digest_dual_channel.json` |
| Behavioral Social Hooks (daily) | _(import from repo)_ | No | No | `behavioral_social_hooks_daily.json` |
| Sentry → WhatsApp Alert | _(import from repo)_ | No | Yes | `sentry_whatsapp_alert.json` |
| Weekly Digest (Email + WhatsApp) | `u9Clzuvkj0EwftD6` | Yes | Yes | `weekly_digest_dual_channel.json` |
| Growth Insights Content (Daily) | `vsKlRaVXksh5opku` | Yes | Yes | `growth_insights_content_daily.json` |
| User Retention Campaigns (Daily) | `RfUs2yt0ICOzU9vH` | Yes | Yes | `user_retention_daily.json` |
| Referral Weekly Digest (Monday) | `l6goH0KwzDo6VyJM` | Yes | Yes | `referral_weekly_digest.json` |
| Trigger Scrape Targets (Hourly) | `scrapeTargetsTriggerHourly001` | Varies | Yes | `scrape_targets_cron_hourly.json` |
| Central Error Handler | `zedcvCentralErrorHandler001` | No | Yes (assign to crons) | `error_handler.json` |

**Growth automation audit:** [docs/GROWTH_AUDIT_2026_06_24.md](../../docs/GROWTH_AUDIT_2026_06_24.md)

**Stage 3 fixes (2026-06-24):** `scrape_targets_cron_hourly.json` now calls `POST /api/v1/admin/scrape-targets/trigger` with `X-INGEST-API-KEY` (was broken `/admin/...` + `x-admin-api-key`). `daily_digest_dual_channel.json` sets `timezone: Africa/Lusaka`. Deprecated duplicates marked `active: false`. Cron HTTP nodes have 3× retry. See `error_handler.json` for global failure alerts.

**Digest dedup (human checklist):** [docs/RUNBOOK_N8N_DIGEST_DEDUP.md](../../docs/RUNBOOK_N8N_DIGEST_DEDUP.md) — `MW5KETbBdrAOk04y` deactivated 2026-06-24; canonical digest is `FPqbH9bEsvRtg9Ay` (replaces archived `j6U2CDRZi0FI5G32`). Keep `bqBV6XNPu3z3Ikx5` active.

**Deep-enrich dedup (human checklist):** Primary path is **backend post-ingest** (`POST_INGEST_DEEP_ENRICH_ENABLED=true`, default `POST_INGEST_DEEP_ENRICH_MAX_LIMIT=15`, `include_review_queue=true`). Deactivate redundant n8n enrich paths — see [Post-ingest deep-enrich + review queue](#post-ingest-deep-enrich--review-queue) below.

## CV email intake (F6 — WhatsApp/email-first flow)

Lets job-seekers send their CV to a dedicated inbox (e.g. `apply@vergeo.company`)
instead of filling the web form. n8n watches the inbox and forwards the first
attachment to the backend, which parses + matches it and replies on WhatsApp
with the "your matches are in" congratulations.

**Workflow:** `cv_email_intake.json` → `POST {{FASTAPI_URL}}/api/v1/intake/cv`
(multipart: `file` binary + `email` form field), header `INGEST_API_KEY`.

**Import / activate**

1. n8n → **Workflows** → **Import from File** → `cv_email_intake.json`
2. Set the **IMAP** credential on the trigger node (apply@ inbox).
3. Env: `FASTAPI_URL`, `INGEST_API_KEY` (same values as OCI `apps/backend/.env`).
4. **Activate**, then email a test CV to the inbox and confirm the response
   `status: "matched"` and a WhatsApp congratulations to the sender's number.

**Backend behaviour** (`app/api/v1/intake.py` → `app/services/cv_ingest.py`):
- Resolves an **existing** user by phone/email. Unknown senders return
  `status: "not_registered"` (no auto-registration in v1 — see PR notes).
- On success: parses/embeds/stores the CV, runs on-demand matching, and sends
  the one-time WhatsApp congratulations (`app/services/match_congrats.py`).
- WhatsApp document intake (sending a CV straight to the WAHA number) is the
  planned fast-follow; it reuses the same `/intake/cv` endpoint.

## Sentry → WhatsApp alerts (Wave A.1)

Forwards Sentry issue-alert webhooks to the operator via WAHA. Full setup and **test fire** steps: `docs/SENTRY_ALERTS.md`.

**Import / activate**

1. n8n → **Workflows** → **Import from File** → `sentry_whatsapp_alert.json`
2. Env: `WAHA_API_URL`, `WAHA_API_KEY`, `ADMIN_ALERT_PHONE` (+260 E.164)
3. **Activate** and copy the **production** webhook URL (`…/webhook/sentry-alert`)
4. Sentry → **Alerts** → create rule → action **Webhooks** → paste URL
5. Smoke: `curl -X POST …/webhook/sentry-alert` with sample JSON (see docs) or trigger a test error

## Uptime monitoring

UptimeRobot free-tier setup for `GET /api/v1/health`: `UPTIME_MONITORING.md` in this directory.

Expected JSON includes `"status": "healthy"`, `"supabase": true`, `"waha": true`, plus config flags `redis_configured`, `vapid_configured`, `resend_configured`, `sentry_configured`.

## Digest cron: which to keep?

Full step-by-step (deactivate legacy IDs, smoke, rollback): **[docs/RUNBOOK_N8N_DIGEST_DEDUP.md](../../docs/RUNBOOK_N8N_DIGEST_DEDUP.md)**.

| Workflow | ID | Repo `recommendedActive` | Role |
| --- | --- | --- | --- |
| ZedApply - Daily Digest (Email + WhatsApp) | `j6U2CDRZi0FI5G32` | Yes | **Canonical** 07:00 batch → `daily_digest.py` |
| Zed CV - Match Cron Every 12h | `bqBV6XNPu3z3Ikx5` | Yes | Auto-match; may call `_send_due_digest` when new jobs credited |
| ZedApply — Notification Digest (Every 24h) | `MW5KETbBdrAOk04y` | **No** | Legacy duplicate of `_send_due_digest` on a fixed 24h timer |
| Zed CV - Daily Match Digest | `XAmpEqMqahFa6uOI` | **No** | Orphan (`deactivate_expired_jobs` only); wrong env pattern — do not extend |

**Keep active:** `j6U2CDRZi0FI5G32` + `bqBV6XNPu3z3Ikx5`.

**Deactivate in n8n UI:** `MW5KETbBdrAOk04y`, `XAmpEqMqahFa6uOI`.

### Canonical 07:00 digest (`j6U2CDRZi0FI5G32`)

- Schedule: `0 7 * * *` (07:00 server time — align TZ with CAT in n8n settings).
- Calls `app/services/daily_digest.py`:
  - `POST /api/v1/admin/trigger-daily-digest-email` → `run_email_daily_digest`
  - `POST /api/v1/admin/trigger-daily-digest-whatsapp` → `run_whatsapp_daily_digest`
- Dedup: `user_notifications` rows per channel (`whatsapp_daily_digest`, `email_digest`).
- Auth: `INGEST_API_KEY` / `X-ADMIN-API-KEY` (see `admin_ingest.py`). If OCI sets `ADMIN_API_KEY` ≠ `INGEST_API_KEY`, cron returns 401 until [RUNBOOK_N8N_ADMIN_AUTH.md](../../docs/RUNBOOK_N8N_ADMIN_AUTH.md) Option A or B is applied.

### Legacy notification digest (`MW5KETbBdrAOk04y`) — disable

- Calls `POST /api/v1/matches/send-notifications` → `_send_due_digest` in `matches.py`.
- Dedup: `users.last_notification_at` (24h). Message: `send_match_digest` (not the 07:00 “Good morning …” template).
- Running **both** this and `j6U2CDRZi0FI5G32` risks **two WhatsApp messages the same day** for users with credited matches.

### Match cron `_send_due_digest` vs `daily_digest.py` (intentional)

- **`daily_digest.py`:** scheduled morning batch for `alert_frequency = daily`; re-matches and sends jobs not yet in `user_notifications` for the digest channel.
- **`_send_due_digest`:** fires from `POST /matches/cron-tick` only when **new matches were credited** in that 12h tick (plus the legacy `send-notifications` workflow if left active). Updates `last_notification_at`.
- Mid-day post-match WhatsApp + next-morning 07:00 batch is expected; duplicate **schedulers** (`MW5KETbBdrAOk04y` + `j6U2CDRZi0FI5G32`) is not.

## Supabase heartbeat

Required so Supabase free tier does not pause after 7 days idle (`AGENTS.md` invariant).

**Import / activate**

1. n8n → **Workflows** → **Import from File** → `heartbeat_workflow.json`
2. Set env: `SUPABASE_URL`, `FASTAPI_URL`, and **one** service-role secret (see below)
3. **Activate** workflow (toggle on)
4. Smoke: run once manually; expect HTTP 200 from `POST …/rest/v1/rpc/heartbeat` and `GET …/api/v1/health`

Prod instance already has workflow `qA4Zi46MAWx3gTTL` active as of 2026-05-30.

### Republish live heartbeat (`qA4Zi46MAWx3gTTL`)

Use when repo `heartbeat_workflow.json` changes (env fallback, nodes) or live still uses only `SUPABASE_ZEDCV_SERVICE_KEY` while docs say `SUPABASE_SERVICE_ROLE_KEY`.

1. Sign in to `https://automation.vergeo.company`.
2. **Workflows** → open **ZedApply - Supabase Heartbeat** (ID `qA4Zi46MAWx3gTTL`).
3. Open **Supabase Heartbeat** (HTTP Request) → **Headers**:
   - **apikey** and **Authorization** → set both values to:
     `={{ $env.SUPABASE_SERVICE_ROLE_KEY || $env.SUPABASE_SERVICE_KEY || $env.SUPABASE_ZEDCV_SERVICE_KEY }}`
   - **Authorization** prefix stays `Bearer ` (expression mode: `=Bearer {{ … }}` per repo export).
4. Confirm **Every 6 Hours** still triggers both **Supabase Heartbeat** and **API Health Check** in parallel.
5. **Settings → Variables** (or container env): ensure `SUPABASE_URL` and at least one key name above is set. Live OCI historically used `SUPABASE_ZEDCV_SERVICE_KEY`; either keep that name or alias the same secret to `SUPABASE_SERVICE_ROLE_KEY` — the expression accepts all three.
6. **Save** → **Publish** (workflow must stay **Active**).
7. **Execute workflow** once → execution log: **Supabase Heartbeat** HTTP 200; **API Health Check** HTTP 200 with `"status": "healthy"` (or documented degraded flags).

Or re-import `infra/n8n/heartbeat_workflow.json` into a draft, diff the **Supabase Heartbeat** node headers, merge into `qA4Zi46MAWx3gTTL`, then publish — do not deactivate the canonical ID during cutover.

**Duplicate:** `Zed CV - Supabase Heartbeat` (`Gun5al1RkCKPSlfW`) is also active and runs the same 6h schedule. Keep one (prefer `qA4Zi46MAWx3gTTL` + service role key) and **deactivate** the other to avoid redundant RPC calls.

### Supabase service-role env names (drift)

| Name | Typical use |
| --- | --- |
| `SUPABASE_SERVICE_ROLE_KEY` | Documented canonical name (README, new exports) |
| `SUPABASE_SERVICE_KEY` | Backend scripts / CI |
| `SUPABASE_ZEDCV_SERVICE_KEY` | Legacy n8n OCI compose |

HTTP nodes in repo exports resolve: `SUPABASE_SERVICE_ROLE_KEY` → `SUPABASE_SERVICE_KEY` → `SUPABASE_ZEDCV_SERVICE_KEY`. No workflow change required if only the legacy name is set.

## Admin broadcast: scheduled dispatch

Delivers `admin_notification_campaigns` whose `scheduled_at` is due (see `docs/NOTIFICATIONS_MIGRATIONS.md`).

**Prerequisite:** Supabase migrations **100** (`100_in_app_notifications.sql`) and **101** (`101_admin_broadcast_notifications.sql`) must be applied on the target project before this workflow is useful. Until then, the dispatch endpoint may return empty results or schema errors.

**Import / activate**

1. n8n → **Import from File** → `admin_notifications_dispatch.json`
2. Env: `FASTAPI_URL`, `INGEST_API_KEY` (same `INGEST_API_KEY` header pattern as `daily_digest_dual_channel.json`)
3. **Activate**; smoke `POST …/api/v1/admin/notifications/dispatch` with `INGEST_API_KEY` header
4. Optional: schedule a test campaign with `scheduled_at` in the past and confirm the next hourly run sets status to `completed`

## Bwana chat: backend vs n8n

**Recommended (OCI):** leave `BWANA_N8N_WEBHOOK_URL` empty in `apps/backend/.env` so FAQ, escalation, and LLM run **in-process** (`app/services/bwana_chat.py`). Escalation WAHA uses `bwana_platform_config.escalation_whatsapp_phone` (admin UI `/admin/bwana`). See `docs/BWANA_ADMIN.md`.

The n8n workflow `TPDJ5S1HaRKZTdb1` remains optional for legacy routing; escalation there still uses env `ADMIN_ALERT_PHONE`.

## Bwana chat: FAQ matching weights

Production RPC `match_jobs_for_user` (migration 192) uses **35% semantic / 40% skills / 10% experience / 10% location / 5% recency** (hard floor 35).

Repo export `bwana_chat_pipeline.json` uses these weights in:

- FAQ branch (`how does matching work` / `score`)
- OpenRouter system prompt

**Apply to live n8n**

1. Open workflow `TPDJ5S1HaRKZTdb1`
2. **FAQ and Escalation Router** → replace the `match`/`score` FAQ line with the string from the repo export
3. **OpenRouter Bwana LLM** → update system message `content` to match repo (50/20/15/10/5)
4. Save and publish

### Secret rotation checklist (human)

| Secret | Where | Action |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | n8n env + OpenRouter dashboard | Rotate key; update n8n env; revoke old key |
| `WAHA_API_KEY` | n8n env + WAHA container | Rotate; update n8n; restart WAHA if needed |
| `INGEST_API_KEY` | n8n env + `apps/backend/.env` on OCI | Generate new key; update both; `docker compose up -d --force-recreate zedcv-backend` |
| Job scraper ingest | **Was hardcoded in live** `Send to ZedApply` node | Replace body with `api_key: $env.INGEST_API_KEY` per `job_scraper.json`; rotate ingest key if exposed in logs/git |

Bwana live workflow already uses `$env.OPENROUTER_API_KEY` and `$env.WAHA_API_KEY` (no literals in nodes). Job Scraper **must** be patched on n8n — live still had ingest key in JSON body at export time.

### Job scraper 403 `PERMISSION_DENIED` (Google AI)

If **AI Parse \*** nodes return `Your project has been denied access`, the live workflow is still calling **Google AI Studio** (`generativelanguage.googleapis.com`) with a blocked project. Re-import repo `job_scraper.json`: all four **AI Parse** nodes now use **OpenRouter** (`OPENROUTER_API_KEY`), same as the backend.

### Deep Enrich After Ingest: HTTP 401 Invalid ingest API key

**Symptom:** **Send to ZedApply** returns `ingested > 0`, but **Deep Enrich After Ingest** returns 401.

**Cause:** The node was calling the **public** URL (`https://api.zedapply.com`) with `X-INGEST-API-KEY`. Some proxies strip custom headers on external requests. Ingest works because auth is in the **JSON body** (`api_key`).

**Also:** The backend already runs `schedule_post_ingest_deep_enrich` after every successful ingest — the n8n node is an optional extra pass, not required for jobs to land.

**Fix (n8n UI):** In **Deep Enrich After Ingest**, set URL to the **internal Docker hostname** (n8n and backend share the compose network):

```
={{ ($('Normalize and Deduplicate').item.json.fastapiUrl || 'http://zedcv-backend:8000') + '/api/v1/jobs/deep-enrich-tick?limit=15&include_review_queue=true&api_key=' + encodeURIComponent($('Normalize and Deduplicate').item.json.ingestKey || '') }}
```

Keep `X-INGEST-API-KEY` and `INGEST_API_KEY` headers as `$('Normalize and Deduplicate').item.json.ingestKey` (belt and suspenders). Re-import repo `job_scraper.json` after backend PR merge for query-param fallback.

**Default (budget):** Repo export **disables** this node and disconnects it from **Send to ZedApply** — backend `schedule_post_ingest_deep_enrich` is the single primary path. Re-enable only when `POST_INGEST_DEEP_ENRICH_ENABLED=false` on OCI.

**Smoke from OCI host:**

```bash
KEY=$(grep ^INGEST_API_KEY= ~/zedcv/apps/backend/.env | cut -d= -f2-)
curl -sS -X POST "http://127.0.0.1:8000/api/v1/jobs/deep-enrich-tick?limit=5&include_review_queue=true&api_key=$KEY" | jq .
```

### Send to ZedApply: HTTP 422 on short title (e.g. `"Chef"`)

**Symptom:** **Send to ZedApply** fails with HTTP 422 and
`String should have at least 5 characters` on `jobs[N].title`.

**Cause:** One scraper row had a title shorter than the old ingest minimum (e.g. `"Chef"`). FastAPI validated the whole batch before processing.

**Fix (backend, master after PR #227):** Title minimum is 3 chars (aligned with LLM extractor), and ingest validates **each row** — bad rows land in `errors[]` without failing the batch.

**Fix (n8n, optional):** Re-paste `infra/n8n/snippets/normalize_and_deduplicate.js` into **Normalize and Deduplicate** (drops titles under 3 chars and descriptions under 20 chars before send).

### Send to ZedApply: 422 `description` too short

**Symptom:** HTTP 422 with `String should have at least 20 characters` on `jobs[N].description`.

**Cause:** Live **Normalize and Deduplicate** still used a 10-character floor while FastAPI `JobCreateIngest` requires 20.

**Fix:** Re-import `job_scraper.json` or paste latest `normalize_and_deduplicate.js` (uses `MIN_DESCRIPTION_LEN = 20`), then **Save** → **Publish**.

### Send to ZedApply: 422 `api_key` Field required

**Symptom:** Normalize returns 50 jobs with valid `source_url`, but **Send to ZedApply** fails with HTTP 422 and `"loc":["body","api_key"],"msg":"Field required"`.

**Cause:** The Send node still uses `api_key: $json.ingestKey`, but **Normalize and Deduplicate** does not pass `ingestKey` on the item.

**Fix:** Paste latest `infra/n8n/snippets/normalize_and_deduplicate.js` into the **Normalize and Deduplicate** Code node (it reads `$env` in Code and outputs `fastapiUrl` + `ingestKey`). Then set **Send to ZedApply**:

1. **URL:** `={{ ($json.fastapiUrl || 'http://zedcv-backend:8000') + '/api/v1/jobs/ingest' }}`
2. **Body:** `={{ JSON.stringify({ jobs: $json.jobs, api_key: $json.ingestKey }) }}`

Parentheses around the base URL are **required** — without them, `$json.fastapiUrl || 'http://…' + '/api/v1/…'` short-circuits to bare `https://api.zedapply.com` (no path) and the HTTP node fails with “incorrect host”.

### `$env` red / `[access to env vars denied]` in HTTP Request nodes

**Symptom:** `$env.FASTAPI_URL` or `$env.INGEST_API_KEY` is red in **Send to ZedApply** with `[access to env vars denied]`.

**Cause:** Production n8n sets `N8N_BLOCK_ENV_ACCESS_IN_EXPRESSIONS=true` (or equivalent). **HTTP Request** parameter expressions cannot read `$env`; **Code** nodes still can.

**Fix (preferred on blocked instances):** **Normalize and Deduplicate** (Code node) copies env into the item:

```javascript
fastapiUrl: $env.FASTAPI_URL || 'http://zedcv-backend:8000',
ingestKey: $env.INGEST_API_KEY,
```

Downstream HTTP nodes use `$json.fastapiUrl` and `$json.ingestKey` (see repo `job_scraper.json`). **Deep Enrich After Ingest** uses `$('Normalize and Deduplicate').item.json.*` because it runs after Send.

**Alternative:** Set `N8N_BLOCK_ENV_ACCESS_IN_EXPRESSIONS=false` in the n8n container env and recreate the container — then `$env.*` works directly in HTTP nodes (trade-off: secrets visible in expression editor).

**Settings → Variables:** `FASTAPI_URL` and `INGEST_API_KEY` must still be set (same values as OCI `apps/backend/.env`). If n8n uses process env instead of Variables, set them in docker-compose for the n8n service.

After patch: **Save** → **Publish** → manual test. Expect HTTP 200 `{ "ingested": N, ... }`.

### Ingest HTTP 200 but every job `embedding_failed`

**Symptom:** **Send to ZedApply** returns 200 with `"ingested": 0` and `"errors": [{ "reason": "embedding_failed: …" }]`.

**Cause:** The backend still calls **direct Google Gemini** `embedContent` for each job. Your Google AI Studio project is **PERMISSION_DENIED** (same ban that broke the old scraper Gemini nodes). n8n OpenRouter works for LLM parsing, but **embeddings run inside `zedcv-backend`**, not in n8n.

**Fix on OCI (`~/n8n-docker`):**

1. Ensure `apps/backend/.env` (the file the backend container reads) includes:
   ```
   OPENROUTER_API_KEY=sk-or-...   # same key n8n uses for AI Parse
   EMBEDDING_VIA_OPENROUTER=true   # skip Gemini entirely (recommended)
   ```
   `GEMINI_API_KEY` may be omitted when `EMBEDDING_VIA_OPENROUTER=true` (master after PR #226).
   If the container crash-loops with `gemini_api_key Field required`, either pull that fix
   or temporarily add `GEMINI_API_KEY=unused` until redeployed.
2. Deploy backend code with OpenRouter embedding support (PR #224 branch or `master` after merge):
   ```bash
   # Repo clone on OCI is ~/zedcv (no hyphen) — NOT ~/zed-cv
   cd ~/zedcv && git pull origin master
   # Or, before merge: git pull origin cursor/fix-n8n-ingest-api-key-72f6

   cd ~/n8n-docker
   docker compose build --no-cache zedcv-backend
   docker compose up -d --force-recreate zedcv-backend
   ```
   **If `~/zedcv` does not exist:** clone once with
   `git clone https://github.com/KaluMuso/zed-cv.git ~/zedcv`, then ensure
   `docker-compose.yml` `build.context` points at `~/zedcv/apps/backend` (not a
   tiny vendored copy under `~/n8n-docker`). A ~10 KB build context means the
   image is stale — fix the context path before rebuilding.

3. Smoke — env vars alone are not enough; confirm the **code** is deployed:
   ```bash
   docker exec zedcv-backend grep -c _embed_via_openrouter /app/app/services/embedding.py
   # Must print >= 1. If 0, the container is still on pre-OpenRouter code.

   docker exec zedcv-backend printenv OPENROUTER_API_KEY EMBEDDING_VIA_OPENROUTER | head -2
   curl -s https://api.zedapply.com/api/v1/health | jq '{openrouter_configured, embedding_via_openrouter}'
   ```
   Expect `openrouter_configured: true`, `embedding_via_openrouter: true`, and
   `_embed_via_openrouter` present in the image.
4. Re-run the scraper. Expect `"ingested": N` with N > 0 (duplicates OK on re-run).

Without `EMBEDDING_VIA_OPENROUTER=true`, the backend auto-falls back to OpenRouter only **after** Gemini returns 403 **and** `OPENROUTER_API_KEY` is set. Setting the flag avoids the failed Gemini call on every job.

### OpenRouter spend control (~$30/mo budget)

| Lever | Where | Effect |
| --- | --- | --- |
| **Gemini free embeds** | OCI `EMBEDDING_VIA_OPENROUTER=false` + valid `GEMINI_API_KEY` | Scraped job embeddings use Google free tier instead of OpenRouter |
| **Lower scraper output cap** | `job_scraper.json` AI Parse nodes (`max_tokens: 8192`, was 32768) | Cuts worst-case chat cost per 6h run (~4×) |
| **Smaller deep-enrich batches** | Backend `POST_INGEST_DEEP_ENRICH_MAX_LIMIT=15` (default) | Matches one post-ingest tick cap; avoids duplicate 50-job cron batches |
| **Skip duplicate enrich** | Backend post-ingest ON; disable n8n **Deep Enrich After Ingest** + **Deep Enrich Cron** | One enrich path per ingest instead of three |
| **Daily cap** | `LLM_DAILY_SPEND_CAP_USD` in backend `.env` | Hard stop when estimated LLM spend exceeds cap |

Re-import `job_scraper.json` after changing `max_tokens` or Deep Enrich URL/limit.

### Combine All Sources: jobs with `source_url: null`

OpenRouter can return valid `choices[0].message.content` while every job still has `source_url` / `apply_url` null and `posted_at` like `9h ago` or `Posted 19 hours ago`. **Prep \*** nodes extract `href` links into `extractedLinks` before HTML strip; **Normalize and Deduplicate** reads those links from each Prep node (by branch index) and fuzzy-matches titles to URLs when the LLM omitted `source_url`. It keeps per-job aggregator URLs (e.g. `gozambiajobs.com/jobs/123-slug`) and drops homepages only. It also converts relative `posted_at` to ISO `YYYY-MM-DD`.

**Source of truth:** `infra/n8n/snippets/normalize_and_deduplicate.js` — paste the full file into the n8n **Normalize and Deduplicate** Code node, or re-import `job_scraper.json` (the export embeds the same code).

### Post-ingest deep-enrich + review queue

After scraper ingest, jobs often land in the admin **review queue** (`is_review_required=true`) when apply path or closing date is missing. Deep-enrich fetches `source_url`, runs LLM extraction, splits multi-role listings, and re-runs review-state so rows can auto-activate when contacts and deadlines are found.

**Primary path (recommended — one enrich tick per ingest):**

| Component | Setting | Role |
| --- | --- | --- |
| **Backend post-ingest** | `POST_INGEST_DEEP_ENRICH_ENABLED=true` (default), `POST_INGEST_DEEP_ENRICH_MAX_LIMIT=15` | Fires `run_deep_enrich_tick(limit≤15, include_review_queue=true)` after every successful `/jobs/ingest` |
| **Job scraper n8n node** | **Deep Enrich After Ingest** — disabled in repo export | Duplicate LLM pass on every scrape; leave disabled unless backend path is off |
| **6h cron n8n workflow** | **Zed CV - Deep Enrich Cron Every 6h** (`9szi5Hx0EGCrDo8P`) — deactivate | Backlog tick only; redundant when post-ingest is ON |

**Deactivate in n8n UI (when backend post-ingest is ON):**

1. **Zed CV - Deep Enrich Cron Every 6h** — workflow ID `9szi5Hx0EGCrDo8P` → toggle **Inactive**.
2. **ZedApply Job Scraper** (`rsgZLi6UAcC3lXvu`) → confirm **Deep Enrich After Ingest** is disabled/disconnected (repo default after re-import).

**Re-enable cron only if** you set `POST_INGEST_DEEP_ENRICH_ENABLED=false` on OCI and need a scheduled backlog enrich. Repo `deep_enrich_cron_6h.json` calls:

```
POST http://zedcv-backend:8000/api/v1/jobs/deep-enrich-tick?limit=15&include_review_queue=true&api_key=…
```

(300s HTTP timeout; no trailing spaces in query params — live drift was `limit=50 ` without `include_review_queue`.)

**Alternate path (n8n-only — not recommended with default backend):**

| Path | When to use |
| --- | --- |
| **n8n scraper only** | Set on OCI `POST_INGEST_DEEP_ENRICH_ENABLED=false`, recreate backend. Re-enable **Deep Enrich After Ingest** in `job_scraper.json` (`limit=15`, internal `http://zedcv-backend:8000`, 300s timeout). |
| **6h cron only** | Same backend flag false; activate `9szi5Hx0EGCrDo8P` instead of scraper follow-up — not both. |

**One job at a time (manual / Loop Over Items):**

```bash
curl -sS -X POST "https://api.zedapply.com/api/v1/jobs/deep-enrich-tick?limit=1&include_review_queue=true&api_key=YOUR_INGEST_KEY"
```

In n8n, use **Loop Over Items** with `limit=1` per iteration (or `limit=5–10` per HTTP call for small batches).

**Optional pacing:** `DEEP_ENRICH_INTER_JOB_DELAY_SEC=1` sleeps between jobs inside one tick (reduces LLM burst).

Re-import `job_scraper.json` after any change to Prep, Normalize, or Deep Enrich nodes.

## Job Scraper — publish repo export to live n8n (`rsgZLi6UAcC3lXvu`)

Repo files are the source of truth:

| File | Role |
| --- | --- |
| `job_scraper.json` | Full workflow export (live ID in `_comment` + `meta.n8nWorkflowId`) |
| `snippets/normalize_and_deduplicate.js` | **Normalize and Deduplicate** Code node (title ≥ 3, description ≥ 20 — matches `JobCreateIngest`) |

### Export (repo → file, already done in git)

Workflow JSON in git is updated when you merge a PR that touches `infra/n8n/job_scraper.json`. No separate export step is required unless you edited live n8n first — then export from the UI and commit the diff.

### Import / publish (file → `automation.vergeo.company`)

1. Sign in to [https://automation.vergeo.company](https://automation.vergeo.company).
2. **Workflows** → open **ZedApply Job Scraper** (ID `rsgZLi6UAcC3lXvu`).
3. **⋮** menu → **Import from File** → choose `infra/n8n/job_scraper.json` from the merged branch.
   - Prefer **Update existing workflow** (same ID) so credentials and schedule stay attached.
   - If n8n offers a duplicate, cancel and open `rsgZLi6UAcC3lXvu` first, then import again.
4. **Settings → Variables** (instance): confirm `OPENROUTER_API_KEY`, `INGEST_API_KEY`, `FASTAPI_URL` (and optional `OPENROUTER_MODEL=google/gemini-2.5-flash`).
5. Map credentials on the four **AI Parse \*** nodes (OpenRouter HTTP Header Auth — not Google AI).
6. **Save** → **Publish** (workflow must stay **Active** for the 12h schedule).
7. **Execute workflow** (manual) → **Send to ZedApply** should return HTTP 200 with `{ "ingested": N, ... }` (per-row 422s for thin rows should be rare after Normalize).

**Partial patch (no full re-import):** paste `infra/n8n/snippets/normalize_and_deduplicate.js` into the **Normalize and Deduplicate** Code node only, then Save → Publish.

### Drift checklist (live vs repo)

| Guard | Backend (`JobCreateIngest`) | Repo Normalize node |
| --- | --- | --- |
| Title | `min_length=3` | `MIN_TITLE_LEN = 3` |
| Description | `min_length=20` | `MIN_DESCRIPTION_LEN = 20` |
| OpenRouter cap | — | `max_tokens: 8192` on all four **AI Parse \*** nodes |

If live still uses description ≥ 10 or title checks missing, re-import or re-paste the snippet before the next scheduled scrape.

---

## Job Scraper — patch live workflow (node-level reference)

Repo export `job_scraper.json` is the source of truth. Live n8n must match it before the next scrape run.

1. Sign in to `https://automation.vergeo.company`.
2. **Workflows** → open **ZedApply Job Scraper** (ID `rsgZLi6UAcC3lXvu`).
3. **Settings → Variables**: `OPENROUTER_API_KEY` (required), optional `OPENROUTER_MODEL=google/gemini-2.5-flash` (repo default; `max_tokens` 8192 on AI Parse nodes).
4. Re-import `infra/n8n/job_scraper.json` or update all four **AI Parse \*** nodes to POST `https://openrouter.ai/api/v1/chat/completions` with Bearer auth (remove **Google AI** credential).
5. Open the **Send to ZedApply** HTTP Request node.
6. Set **Method** `POST` and URL:
   `={{ ($json.fastapiUrl || 'http://zedcv-backend:8000') + '/api/v1/jobs/ingest' }}`
7. **Body** → JSON (expression mode):
   `={{ JSON.stringify({ jobs: $json.jobs, api_key: $json.ingestKey }) }}`
   Use `$json.*` not `$env.*` when `N8N_BLOCK_ENV_ACCESS_IN_EXPRESSIONS` is enabled (see troubleshooting above).
8. **Settings** → **Variables** (instance): confirm `INGEST_API_KEY` and `FASTAPI_URL` are set (same values as OCI `apps/backend/.env` ingest secret and public API base).
9. **Save** → **Publish** (activate if the toggle was off).
10. **Execute workflow** (manual test) → open the execution → **Send to ZedApply** should return HTTP 200 with `{ "ingested": … }` (zeros are OK on an empty scrape).
11. If the old ingest key ever appeared in git, n8n execution logs, or Slack: **rotate** `INGEST_API_KEY` on OCI and n8n, then `docker compose up -d --force-recreate zedcv-backend` (not `restart`).

Optional: re-import `job_scraper.json` via **Import from File** on a draft copy, diff nodes, then merge credential mappings — do not overwrite live credentials blindly.

### Duplicate Supabase heartbeat (`Gun5al1RkCKPSlfW`)

Two heartbeats were active on 2026-05-30. Keep **`qA4Zi46MAWx3gTTL`** (repo: `heartbeat_workflow.json`) and **deactivate** the duplicate:

1. **Workflows** → **Zed CV - Supabase Heartbeat** (ID `Gun5al1RkCKPSlfW`).
2. Toggle **Inactive** (unpublish).
3. Confirm **Supabase Heartbeat** (`qA4Zi46MAWx3gTTL`) stays **Active** with the 6h schedule.

No API access from this repo — ops performs the toggle in the n8n UI.

## Central error handler (Stage 3)

Import `error_handler.json`, activate it, then assign it as the **Error Workflow** on each production cron (Settings → Error Workflow). On failure it POSTs to the backend's `POST /api/v1/admin/ops/error-alert` (auth: `INGEST_API_KEY` header), which enqueues a WhatsApp operator alert deduped to at most **one per workflow per UTC hour** via the notification_queue idempotency key — a cron failing every 5 minutes produces a single message, not a flood.

1. n8n → **Import from File** → `error_handler.json`
2. Env: `FASTAPI_URL`, `INGEST_API_KEY`
3. **Activate** the error-handler workflow
4. On each cron workflow (digest, match, heartbeat, scrape targets, etc.) → **Settings** → **Error Workflow** → select **Zed CV - Central Error Handler**
5. Smoke: temporarily break a test cron URL and confirm one alert (then revert)

## Scrape targets hourly cron

Repo: `scrape_targets_cron_hourly.json` (ID `scrapeTargetsTriggerHourly001`).

- Schedule: every 1 hour
- Endpoint: `POST /api/v1/admin/scrape-targets/trigger`
- Auth: **Load cron env** → `X-INGEST-API-KEY` + `X-ADMIN-API-KEY` (requires Stage 2 backend `require_admin_or_ingest_key` on `/trigger`)
- Env: `FASTAPI_URL`, `INGEST_API_KEY`, optional `ADMIN_API_KEY`

**Common mistake (fixed 2026-06-24):** live workflow called `/admin/scrape-targets/trigger` (404) with `x-admin-api-key` only.

## Validate exports (CI / local)

```bash
python scripts/n8n_sync.py --validate
cd apps/backend && python3 -m pytest tests/test_n8n_workflow_exports.py -v
```

## Subscription renewal reminder (cron vs label)

Repo: `subscription_renewal_reminder.json` (canonical). **`subscription_renewal_reminder_daily.json` is deprecated** — same workflow, do not import both.

| Item | Value |
| --- | --- |
| Cron | `0 8 * * *` |
| n8n server TZ | **UTC** on OCI (default; confirm **Settings → Timezone** in n8n UI) |
| Fires at | **08:00 UTC** = **10:00 CAT** (Zambia, UTC+2) |
| Endpoint | `POST /api/v1/admin/trigger-renewal-reminders` via **Load cron env** → `$json.ingestKey` / `$json.adminKey` |

**Common mistake:** a trigger node labeled “Every Day at 9AM” while cron is `0 8 * * *` — that is **not** 09:00 CAT (would need `0 7 * * *` for 07:00 UTC). Rename the node to **Daily 08:00 UTC (10:00 CAT)** after republish.

To target **09:00 CAT** instead, set cron to `0 7 * * *` and rename the trigger accordingly.

## Admin cron auth (`ADMIN_API_KEY` vs `INGEST_API_KEY`)

When `ADMIN_API_KEY` is set on the backend and **differs** from `INGEST_API_KEY`, workflows that only send `INGEST_API_KEY` get **401** on `POST /api/v1/admin/*` (batch-match, digests, review-queue alert, renewal reminders).

| Fix | Doc |
| --- | --- |
| **Recommended:** set `ADMIN_API_KEY` === `INGEST_API_KEY` on OCI + n8n | [RUNBOOK_N8N_ADMIN_AUTH.md](../../docs/RUNBOOK_N8N_ADMIN_AUTH.md) Option A |
| **Separate keys:** set `ADMIN_API_KEY` in n8n; re-import repo exports with `X-ADMIN-API-KEY` | Same runbook Option B |

Repo admin-cron exports use a **Load cron env** Code node (`adminKey: $env.ADMIN_API_KEY \|\| $env.INGEST_API_KEY`) so HTTP nodes avoid `$env` when `N8N_BLOCK_ENV_ACCESS_IN_EXPRESSIONS=true`. **Do not publish** to live n8n without maintainer sign-off.

## Required n8n environment variables

```
FASTAPI_URL=https://api.zedapply.com   # or internal docker URL
INGEST_API_KEY=...
ADMIN_API_KEY=...   # optional; must match backend resolve_admin_api_key (see runbook)
SUPABASE_URL=...
SUPABASE_SERVICE_ROLE_KEY=...   # or SUPABASE_SERVICE_KEY / SUPABASE_ZEDCV_SERVICE_KEY (see heartbeat section)
WAHA_API_URL=...
WAHA_API_KEY=...
OPENROUTER_API_KEY=...
OPENROUTER_MODEL=google/gemini-2.5-flash
ADMIN_ALERT_PHONE=+260...
SENTRY_ALERT_WEBHOOK_PATH=sentry-alert
```

`SENTRY_ALERT_WEBHOOK_PATH` is informational — the path is fixed in `sentry_whatsapp_alert.json`. Sentry alert rules should target the n8n production webhook URL for that path.

Gemini scraper nodes use n8n credential type **Google PaLM/Gemini API** (`googlePalmApi`), not env vars.

## Import any workflow JSON

1. n8n UI → **Workflows** → **Import from File**
2. Map credentials (Gemini on scraper nodes)
3. Confirm env vars
4. Activate

Or use n8n MCP `create_workflow_from_code` / `update_workflow` after `validate_workflow`.

## CI sync (n8n Sync workflow)

`.github/workflows/n8n-sync.yml` imports every `infra/n8n/*.json` into the
live instance on master pushes touching `infra/n8n/**` (or manually via the
Actions tab → n8n Sync → Run workflow). It requires two repository secrets
(Settings → Secrets and variables → Actions):

- `N8N_URL` — e.g. `https://automation.vergeo.company`
- `N8N_API_KEY` — created in n8n under Settings → API

Workflows are matched by NAME and imported/updated as inactive unless the
JSON sets `"active_on_import": true`. The sync never deactivates a live
workflow. Secrets were first configured 2026-07-04 — runs before that date
failed with "N8N_URL environment variable is required".

### `manual/` — credential-bearing workflows (NOT auto-synced)

The importer PATCHes each matched workflow's `nodes` wholesale, so any node
that references an n8n **credential** (rather than an `$env` header) would have
its credential reference overwritten by the export's placeholder on every sync,
breaking the live workflow. Every top-level export authenticates via `$env`
for exactly this reason.

`cv_email_intake.json` is the exception — IMAP requires a stored credential —
so it lives in `infra/n8n/manual/`, which the top-level `*.json` glob does not
descend into. These exports are documentation/templates only; manage them in
the n8n UI: **Import from File**, attach the credential, then activate. Do not
move them back to the top level unless you first remove the credential node.

## Supply round 2 (2026-11)

### LinkedIn: 5 pages per run (`job_scraper.json`)

The LinkedIn branch used to fetch only the first guest search page (25 cards, empty keyword), which is why LinkedIn produced ~36 jobs/month. It now runs:

`LinkedIn Page Plan` (5 items: `start=0,25,50,75,100`, `location=Zambia`, `f_TPR=r604800`) -> `Fetch LinkedIn Zambia` (one request every 4 s) -> `Prep LinkedIn Body` (drops cards already seen on an earlier page, de-duplicated by LinkedIn job id) -> `AI Parse LinkedIn` (one LLM call per page, 1.5 s apart, so each response stays under the 8192-token output cap) -> `Merge LinkedIn Pages` (one `{jobs: [...]}` item) -> `Combine All Sources` (unchanged downstream extraction). `Normalize and Deduplicate` now reads link pools with `.all()` so multi-page sources keep every page's links. Code for the new/changed nodes lives in `snippets/` (`linkedin_page_plan.js`, `prep_linkedin_body.js`, `merge_linkedin_pages.js`).

- **geoId:** the request uses the text filter `location=Zambia`. To pin the country exactly, open `https://www.linkedin.com/jobs/search/?location=Zambia` in a browser, copy the `geoId=` number from the address bar and paste it into `GEO_ID` in `linkedin_page_plan.js` (and the **LinkedIn Page Plan** node). It was not hard-coded because it could not be verified from the build environment.
- **ToS / blocking risk:** LinkedIn's User Agreement prohibits automated scraping, and the guest endpoint is unauthenticated and rate-limited. A blocked or rate-limited page simply yields no cards (the run still completes). Keep the delays; do not raise the page count or frequency, and do not add logged-in cookies. If LinkedIn complains or starts returning 429/999 consistently, delete the LinkedIn branch rather than escalating.
- **Import:** merging this PR to `master` triggers `.github/workflows/n8n-sync.yml`, which updates workflow `rsgZLi6UAcC3lXvu`. Manual alternative: n8n -> workflow `ZedApply Job Scraper` -> Import from File -> `infra/n8n/job_scraper.json` (or `python3 infra/n8n/import_workflows.py`), then Save -> Publish. Test with the **Manual Test** trigger and check that `Fetch LinkedIn Zambia` shows 5 executions.

### Expired jobs: daily auto-hide (no n8n workflow needed)

`pg_cron` job `zedcv-deactivate-expired-jobs` already runs in production (migrations 067/141, verified `active=true` in `SCHEMA_DRIFT_AUDIT_2026_07_03.md`). Migration `199_supply_round2.sql` replaces its function so it uses the Lusaka calendar date, sets `deactivation_reason='expired'`, `closure_reason` and `closed_at`, removes the job from the review queue, and moves the schedule to 23:30 UTC (= 01:30 Africa/Lusaka). Nothing is deleted. Apply the migration in the Supabase SQL editor, then verify:

```sql
SELECT jobname, schedule, active FROM cron.job WHERE jobname = 'zedcv-deactivate-expired-jobs';  -- 30 23 * * *
SELECT public.deactivate_expired_jobs();   -- run once now; returns rows hidden
```

Manual/fallback trigger (also fixed to return the real count): `POST /api/v1/admin/jobs/bulk-deactivate-expired` (admin auth).
