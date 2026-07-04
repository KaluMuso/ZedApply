# ZedApply Platform Audit & Investigations — 2026-07-03

Scope: the eleven reported issues (root causes + fixes), a page-by-page health
review of the web app (user + admin), the backend surface, and every
automation — checked against the **live** Supabase database and the **live**
n8n instance, not just the repo.

Fixes shipped on branch `claude/investigations-ui-fixes-osy3dz`. Migrations
171 and 172 are already applied to the live database.

---

## Part 1 — Investigation results

### 1.1 "Broadcast to all users only reached one tier" — NOT a tier bug ✅ fixed

The audience query was always correct: audience=`all` queues **every** user.
Live evidence (campaign `NGO jobs in Zambia`, 2026-07-03): 29 recipients
queued → **1 sent, 28 skipped** with `skip_reason=no_active_subscriptions`.

Web Push can only reach browsers that granted notification permission. Only
**2 of 30 users** have any `web_push_subscriptions` row (1 super_standard,
1 starter, 0 of 27 free) — so a broadcast "reaching only one tier" was just
push-subscription coverage, invisible in the old UI which reported bare
success.

Real defects found and fixed while investigating:
- Delivery fetched pending recipients **unpaginated** → silently capped at
  ~1000 recipients (PostgREST default). Now drains in 500-row pages.
- Delivery ran synchronously inside the compose request → timeout risk on
  big audiences. Now a BackgroundTask; POST returns `status=sending`.
- Skipped users were counted as **failed**. Now tracked separately
  (migration 171, `recipients_skipped`) and shown in the admin UI as
  `Queued 29 · Sent 1 · Skipped 28 (no push subscription)` with a
  recent-campaigns history panel (`GET /admin/notifications/campaigns`).

**Recommendation:** push reach is 2/30. Add a (dismissable) notification
opt-in prompt after a high-value action (e.g. first match view), and consider
WhatsApp broadcast as the primary reach channel — 100% of users have a phone
number on file.

### 1.2 "Only 3 matches even after refresh" — month-window display bug ✅ fixed

The feed only showed matches **credited in the current Lusaka calendar
month**. Matches upsert on `(user_id, job_id)` and are never re-credited, so
at month rollover previously delivered matches vanish forever.

Live evidence (your account, Super Standard/unlimited): 53 stored matches all
scoring ≥50 — 50 credited 2026-06-23, 3 credited 2026-07-02 by the nightly
batch → July feed = 3. Refresh could never fix it: the rows already exist.

Fix: `fetch_delivered_match_rows` now shows credited matches **while their
job is still open** (plus the standard 3-day grace window). The month window
still governs quota counting and crediting, so limited tiers are unchanged.
Your ~50 June matches whose jobs are still open reappear immediately.

### 1.3 "Are all tiers working as they should?" — Yes, verified

| Tier | Price | Matches/mo | Cover letter | Interview prep | Tailored CV | WhatsApp digests |
|---|---|---|---|---|---|---|
| Free | K0 | 3 (welcome bonus 7 in month 1) | — | — | — | — |
| Starter | K125 | 50 | — | — | — | ✓ |
| Professional | K250 | 125 | ✓ | — | ✓ | ✓ |
| Super Standard | K500 | Unlimited | ✓ | ✓ | ✓ | ✓ |

- Source of truth is the `tier_config` table (admin-editable) with code
  fallbacks in `schemas/subscription.py`; gates enforced in
  `core/tier_gating.py` (`verify_tier_access`), WhatsApp digest gating in
  `services/notification_channels.py` (paid + verified phone required).
- Free = 3/month is deliberate (migration `055_free_tier_promo`), plus
  referral bonuses (`tier_gating.py`) and expiry auto-downgrade
  (`effective_subscription_tier`).
- Boosters (Tailored CV K20 / Cover Letter K15 / Interview Prep K40) are
  tier-independent pay-per-use via `booster_sku`/`user_entitlements`
  (migration 112) and Lenco.
- Live subscriber split: 27 free, 1 starter, 2 super_standard.

Nothing broken found in gating. The "one tier" broadcast impression (1.1)
and the 3-match feed (1.2) were the two things that *looked* like tier bugs.

### 1.4 Thin M&E job published without review ✅ fixed

`compute_review_state` only checked **apply path + deadline** — and ingest
defaults a missing deadline to today+14d *before* the check (deliberate,
PR #314), so any job with an apply URL sailed straight to published no matter
how thin. Live DB: **196 of 299 active jobs** have descriptions under 300
chars.

Fix: content-quality gates at ingest/edit time. Description < 300 chars →
`thin_content`; fewer than 3 skills → `insufficient_skills`. Such jobs stay
live (they are actionable) but land in the admin review queue with labeled
flags. Deep-enrich clears `thin_content` when it fattens a description. No
retroactive flagging of the existing 299 (a one-off backfill can be run later
if you want the 196 thin ones queued).

Root cause of thin descriptions in the first place — see 1.8 (deep-enrich
cron is OFF) and 1.6 (the scrape-targets prompt never asks for descriptions).

### 1.5 Force scrape not working properly ✅ fixed

Four compounding defects:
1. Ran the whole scrape synchronously in the HTTP request; the Playwright
   fallback alone takes ~50s → gateway timeout → generic "Failed to force
   scrape" toast even when work was happening.
2. Unknown target returned HTTP 200 `{"error": ...}` → UI showed
   "Found undefined items".
3. Exceptions were unhandled (one bad page = raw 500).
4. `last_scraped_at` only stamped on full success → "Never" after timeouts.

Fix: force scrape now starts a background run (`scrape_target_runs`,
migration 172), returns a `run_id`, and the admin UI polls
`GET /admin/scrape-targets/force/{run_id}` every 5s until it reports
`Found X items, inserted Y` or the actual error. `last_scraped_at` is claimed
at start (so the hourly n8n trigger can't double-scrape mid-run), and zombie
runs are cleaned at startup — same architecture as the tender pipeline.

Also relevant: the hourly "Trigger Scrape Targets" n8n workflow **was only
deployed to the live instance on 2026-07-02** (per its own description) — so
until yesterday, targets only ever ran when force-scraped. Part of the "not
working" impression predates any code defect.

### 1.6 Batch Scrape All Sources — architecture sound, two gaps

The tender pipeline (procurement_sources → PDF download → Gemini extraction
→ `tender_ingestion_runs` polling → zombie cleanup) is well built and did not
need fixing. Two gaps worth knowing:
- **No `ai_cache` on the Gemini batch stack** (`gemini_direct.py`): every
  pipeline run re-pays LLM cost for previously seen documents. The WhatsApp
  extraction stack does cache. CLAUDE.md says all AI calls should go through
  the cache layer. (Not fixed in this branch — worth a follow-up.)
- The **scrape-targets prompt** (`target_scraper.py` `SCRAPE_PROMPT`) only
  extracts `title`/`apply_url`/`location` — no description, no skills. Every
  target-scraped job is born thin and depends entirely on deep-enrich (see
  1.8).
- Note the two source systems are distinct: `scrape_targets` (Force
  Scrape/hourly trigger) vs `procurement_sources` (Batch Scrape All Sources).
  Rows added to one never affect the other.

### 1.7 WAHA unhealthy alerts ✅ improved + runbook

Live 3-day snapshot data: 777 healthy checks, **32 unreachable, 2 STARTING**
— intermittent flapping, currently healthy. The 5-minute health loop only
*alerted*; recovery only existed at backend startup.

Fix: the health loop now attempts `ensure_session_started` when WAHA is
**reachable but the session isn't WORKING** (STARTING/STOPPED/FAILED), with a
15-minute cooldown; it re-checks and skips the alert on success, and failed
attempts are noted in the alert email.

**`unreachable` cannot be fixed from the app** — it means the WAHA container
or the OCI VM itself is down/unresponsive. I have no access to your OCI
instance from this environment (the SSH key is on your Windows machine).
Runbook for the recurring unreachable spikes:

1. SSH to the OCI instance (key: `Documents/Oracle Cloud Instance/Private Key`).
2. `docker ps -a` — check the WAHA container's status and restart count.
   A high restart count with `docker inspect --format '{{.State.OOMKilled}}'`
   = true means memory pressure — the usual culprit on 1GB OCI Micro shapes.
3. `docker stats --no-stream` — if WAHA sits near its memory limit, add swap
   (`sudo fallocate -l 2G /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile`)
   or move WAHA to a bigger shape (A1.Flex 4×24GB is also Always Free).
4. Ensure `restart: unless-stopped` is set in `infra/waha/docker-compose.yml`
   and that a healthcheck is configured so Docker itself restarts a hung
   container.
5. The backend now auto-restarts the *session*; the container/VM layer is the
   remaining manual dependency.

### 1.8 Thin descriptions persist → the Deep Enrich cron was OFF ✅ re-enabled

Discovered from the **live n8n instance**: the "Deep Enrich Cron" workflow
(POST `/api/v1/jobs/deep-enrich-tick`, hourly with limit=3) had been
**inactive since 2026-06-13**. The repo export marks it "optional — disable
when POST_INGEST_DEEP_ENRICH_ENABLED=true", and that flag IS on, so *new*
ingests do get enriched inline. But post-ingest only covers new jobs — the
cron is the only thing that drains the **backlog** (60 jobs in
`pending_enrich`, 196 thin actives), so with it off the backlog was frozen.

✅ **Re-enabled 2026-07-04** (follow-up commit): the cron drains the backlog
at ~72 jobs/day; every LLM call is now ai_cache-backed (see 1.6, also fixed)
so re-runs over unchanged pages cost nothing. Safe to switch off again once
`pending_enrich` hits zero — the repo export's metadata now documents this.

### 1.9 Bwana `public-config` net::ERR_FAILED — transient/client-side, endpoint healthy

The endpoint (`GET /api/v1/bwana/public-config`, unauthenticated) has a 60s
in-process cache and a hardcoded fallback — it can't 500 on a DB hiccup. CORS
allows zedapply.com, www, staging, and vergeo Vercel previews;
`TrustedHostMiddleware` accepts `api.zedapply.com`. The failing console also
shows unrelated Chrome-extension errors and "Slow network detected"
interventions, and the same log's WAHA timeline shows the backend was
restarting that day.

Verdict: most consistent with a transient backend outage (during the WAHA
flapping window) or local network/extension interference, not a code defect.
The widget already fails soft (support footer hidden, chat still works).
If it recurs, check: (a) the page origin is on the CORS allowlist, (b)
`GET https://api.zedapply.com/api/v1/health` at the time of failure, (c)
an extension-free incognito window.

### 1.10 "Match digests" vs "My matches" duplicate ✅ fixed

Both pointed at `/matches` (desktop dropdown ×2 + a third copy in the mobile
drawer). Removed "Match digests"; "My matches" under CAREER DATA is the
single link. "Internships" now lives in the dropdown (and mobile drawer)
instead of the primary navbar, per request.

### 1.11 Footer wrap ✅ fixed

The footer grid was `md:grid-cols-4` with **five** children (brand + Product
+ Explore + Company + Legal), so Legal wrapped to a second row. Now
`sm:2 / md:3 / lg:5` — all five columns share one row on desktop.

---

## Part 2 — Page-by-page health review

Ratings: 🟢 healthy · 🟡 works but has gaps · 🔴 broken/at risk · ⚪ not
exercisable from this environment (needs auth'd browser session).

### 2.1 Public & marketing

| Page | Rating | Notes / improvements |
|---|---|---|
| `/` landing | 🟢 | Solid. Consider surfacing live stats (299 active jobs) for social proof. |
| `/pricing` | 🟢 | Reads `bwana.publicConfig` for yearly toggle; fails soft. |
| `/about`, `/contact`, `/security` | 🟢 | Static, fine. |
| `/legal/*` (+ legacy `/privacy`, `/terms`) | 🟢 | Correction on re-check: the legacy top-level routes are already `permanentRedirect`s to `/legal/*` — no SEO dilution. |
| SEO hubs (`/jobs/location/*`, `/jobs/industry/*`, `/explore/*`, etc.) | 🟡 | Two singular/plural variants exist for categories and locations (`/jobs/category` + `/jobs/categories`, `/jobs/location` + `/jobs/locations`) — consolidate or canonicalize. |
| Sitemaps (5 dynamic) + robots + OG images | 🟢 | Good coverage. |
| `/~offline` PWA fallback | 🟢 | Present. |

### 2.2 Auth & onboarding

| Page | Rating | Notes |
|---|---|---|
| `/auth` (login/signup/OTP) | 🟡 | OTP delivery depends on WAHA — now sturdier with auto-recovery (1.7), but a WAHA outage still blocks logins. Consider an email OTP fallback path. |
| `/onboarding/student` | 🟢 | Works; ties into student verification admin queue. |
| `/m/[token]` magic link | 🟢 | Fine. |

### 2.3 Core app (signed in)

| Page | Rating | Notes / improvements |
|---|---|---|
| `/dashboard` | 🟢 | Good hub. |
| `/matches` | 🟢 (was 🔴) | Month-rollover bug fixed (1.2). Refresh has a sensible 60s cooldown + quota/CV error handling. Improvement: show *why* a match disappeared (job closed) instead of silent removal. |
| `/matches/[id]` detail | 🟢 | Score breakdown matches the migration-060 weights; boosters correctly tier-gated. |
| `/jobs`, `/jobs/[slug]` | 🟡 | Healthy UI, but 196/299 active jobs have thin descriptions (see 1.4/1.8) — content quality is the weak point, not the page. |
| `/internships`, `/tenders`, `/scholarships`, `/companies` | 🟢 | Listing pages fine; Internships now reachable via profile dropdown. |
| `/applications` kanban | 🟢 | Fine. |
| `/notifications` | 🟢 | In-app feed works; broadcasts now also write inbox rows on send. |
| `/profile` (+ CV builder, cv-style) | 🟢 | CV upload → parse → skills flow is the platform's backbone and is well-cached (`ai_cache`). |
| `/settings/*` (6 subpages) | 🟢 | Channel preferences correctly gate WhatsApp to paid tiers. |
| `/interview-prep/*` | 🟢 | Correctly Super-Standard-gated. |
| Bwana chat widget (global) | 🟢 | Fails soft on config errors (1.9). |

### 2.4 Employer & institution portals

| Page | Rating | Notes |
|---|---|---|
| `/employer/*` (dashboard, jobs, shortlist, search, team, billing) | 🟡 | Feature-complete surface, but with 2 paying users the funnel is unproven; instrument usage before investing more here. |
| `/institution(s)/*` | 🟡 | Two parallel route trees (`/institution/(protected)` and `/institutions/dashboard`) — consolidate. |

### 2.5 Admin

| Page | Rating | Notes / improvements |
|---|---|---|
| Overview | 🟢 | Health tiles accurate (verified against DB). "Need review 46" now includes quality flags going forward. |
| Jobs / Jobs New / **Jobs Review** | 🟢 (was 🟡) | Review queue now also receives thin-content/skills flags with labels; reasons merged from both columns. |
| Users | 🟢 | Tier override works (verified in code; `admin.py`). |
| Subscriptions | 🟢 | MRR/churn views fine. |
| Matches | 🟢 | Recent match scores render. |
| **Notifications** | 🟢 (was 🔴) | Now shows sent/skipped/failed breakdown + campaign history; background delivery; pagination fixed (1.1). |
| WhatsApp | 🟢 | Dashboard reads `waha_health_snapshots` — now shows recovery attempts in `sessions_json`. |
| Tier config | 🟢 | Live-edits `tier_config`; matches fallback constants. |
| Bwana | 🟢 | Config/analytics/transcripts work. |
| FAQs / Legal Docs / Social / Referrals / SEO / Student IDs | 🟢 | No issues found in code review. |
| **Scrape Targets** | 🟢 (was 🔴) | Force scrape fixed (1.5); status polling with real errors. Improvement: show last run history per target (data now exists in `scrape_target_runs`). |
| Data Ingest (tender pipeline) | 🟢 | Solid run-status UX; the pattern the force-scrape fix copied. |
| Scraper (`/admin/scraper`) | 🟡 | Not in `admin-nav.ts` (hidden page, like `/admin/jobs/new` + `/admin/jobs/review`) — add to nav or remove. |

---

## Part 3 — Backend & automations

### 3.1 Backend surface
- ~60 routers under `/api/v1` (`main.py:121-220`). One anomaly:
  `growth_automation` is imported but never mounted (`main.py:171`).
  Correction on re-check: this is deliberate — it carries the endpoints for
  the not-yet-deployed content/growth n8n workflows and would collide with
  the mounted `admin_growth` router on `/admin/growth/insights`. Mount it
  (after resolving the path collision) if/when those workflows are deployed;
  delete it if they're abandoned.
- In-process loops: WAHA session bootstrap, scrape-channels bootstrap,
  notification-queue drain (60s), WAHA health (300s, prod-only, now with
  auto-recovery), tender + scrape-target zombie cleanup at startup.
- `/api/v1/health` reports Supabase (via `heartbeat` RPC), WAHA, Redis,
  VAPID, Resend, Sentry, LLM provider.
- Two migration files shared prefix `170` (from PRs #428 and #429, merged
  the same day) — neither was applied to prod yet, and the repo's own
  migration-prefix guard tests were failing on master because of it.
  ✅ Fixed: `170_dedupe_key_conversion_view_safe` renumbered to `173`
  (this branch's new migrations used 171/172).

### 3.2 Live n8n automations (checked on the live instance, not just repo)

Active and healthy: Supabase Heartbeat (6h — the free-tier keepalive),
Job Scraper (12h), tender-scraper-daily (06:00), Trigger Scrape Targets
(hourly — **only deployed 2026-07-02**), Nightly Match Batch (02:00), Match
Cron (12h), Daily + Weekly Digests, Admin Notification Dispatch (**live runs
every 15m**, repo JSON says hourly — update the export), Review Queue Alert
(hourly), Subscription Expiry Downgrade + Renewal Reminder, Notifications
Prune (weekly), Referral Weekly Digest, User Retention (daily), Growth
Insights Content (daily), Bwana Chat Pipeline (webhook), Sentry→WhatsApp
(webhook).

⚠️ **Inactive on the live instance:**
- **Deep Enrich Cron — OFF since 2026-06-13.** Directly explains persistent
  thin job content (see 1.8). Highest-impact single toggle on the platform.
- Notification Digest (24h) — deliberately off (superseded by dual-channel
  digests). Fine.
- The Automated Countdown Engine (closing-soon social posts) — off.

📁 **In the repo but not deployed to live n8n** (drift to resolve either by
deploying or deleting the export): `whatsapp_queue_drain` (backend's 60s
in-process loop covers this), `whatsapp_channel_auto_publish`,
`behavioral_content_engine_v2`, `behavioral_social_hooks_daily`,
`content_factory_v1`, `retention_engine_n8n` (overlaps the deployed User
Retention Campaigns), `weekly_whatsapp_growth_loop`, `cv_email_intake`,
`error_handler`, `daily_digest_workflow` (legacy duplicate),
`subscription_renewal_reminder_daily` (self-labeled deprecated duplicate).

### 3.3 What's missing (prioritized)

1. ~~Re-enable Deep Enrich cron~~ ✅ done 2026-07-04 (backlog drainer; see 1.8).
2. ~~ai_cache for the Gemini batch stack~~ ✅ done 2026-07-04 — all
   `generate_json` batch extraction (scrape targets, tender PDFs, deep
   enrich, job enricher) is cached on content hash in `ai_cache`
   (`cache_type=batch_extract`); unchanged pages/PDFs no longer re-bill.
3. ~~Richer scrape prompt~~ ✅ done 2026-07-04 — `SCRAPE_PROMPT` now extracts
   per-job description text when the listing page has it, and both scrape
   insert paths store it.
4. **Push-subscription reach** (2/30 users) — partially addressed 2026-07-04:
   a soft prompt already existed on /matches (it was starved by the
   month-rollover bug fixed in 1.2, since it requires ≥1 credited match),
   and a manual "Enable on this device" card was added to
   /settings/notifications for declined-cooldown and new-device cases.
   Remaining option: lean on WhatsApp for broadcast (full phone coverage).
5. ~~Email OTP fallback~~ ✅ done 2026-07-04 — discovery: the backend
   already fully supported email OTP (Resend), but the frontend hard-forced
   paid tiers to `channel=whatsapp`, which is exactly why 3 users got 503s
   and couldn't log in during the WAHA outage (Sentry FRONTEND-3). The
   channel toggle now shows for every tier (tier only picks the default),
   and a delivery failure on one channel auto-flips the toggle to the other.
6. **Repo↔live n8n reconciliation** — partially done 2026-07-04 (deprecated
   duplicate renewal-reminder export deleted; dispatch export aligned to the
   live 15m schedule; deep-enrich export un-deprecated). Still open: decide
   on the undeployed content/growth workflow exports
   (whatsapp_channel_auto_publish, behavioral engines, content_factory,
   cv_email_intake, error_handler, weekly_whatsapp_growth_loop,
   retention_engine_n8n).
7. **Route cleanup** — remaining: duplicate SEO hub variants
   (category/categories, location/locations) and the two institution route
   trees. (Legal pages and `growth_automation` turned out to be
   fine/deliberate on re-check — see corrections above.)
8. Optional: backfill the 196 existing thin jobs into the review queue.
   The script now exists — `apps/backend/scripts/backfill_thin_content_review.py`
   (dry-run by default, `--apply` to write, jobs stay live) — but has NOT
   been run: it would grow the admin review queue ~5x. Run it when you're
   ready to work that backlog.

---

## Part 4 — What shipped in this branch

| Commit | Change |
|---|---|
| `7de4a9f` | Navbar: Internships → profile dropdown (+mobile), Match digests dedup, footer one-line |
| `3391d5c` | Broadcast: pagination, background delivery, skipped-vs-failed split, campaigns endpoint + admin history UI (migration 171) |
| `39cdc04` | Matches: credited matches stay visible while job open; quota logic untouched |
| `ec2c814` | Review queue: thin_content + insufficient_skills gates at ingest; labels in admin |
| `8907709` | Force scrape: background runs + status polling (migration 172), 404s, zombie cleanup |
| `cb750c4` | WAHA: auto-restart reachable-but-stopped sessions before alerting |

Verification: full backend pytest suite green; frontend vitest + Next build
green; migrations 171/172 applied to the live database.

---

## Part 5 — Sentry triage (2026-07-04, after the connector was authorized)

Sentry projects: `zedcv-backend`, `zedcv-frontend`, `zedapply-staging`
(org `convergeo-w2`). Findings and actions:

| Issue | Events | State | Action |
|---|---|---|---|
| `NoneType.strip` on `/webhooks/whatsapp` (BACKEND-7) | 2,801 | Top error by volume — WAHA sends `body: null` for media/reactions/status | ✅ Fixed (`or ""` guards + regression tests) |
| `institution_members` missing → `/matches/cron-tick` (BACKEND-3B) | 95 | Broke nightly matching Jun 25–Jul 2; table now exists AND code now guarded | ✅ Resolved in Sentry with evidence comment |
| `users.last_active_at` missing → `/admin/billing/health` (BACKEND-3A) | 61 | Column now exists (migration 149); errors stopped 7d ago | ✅ Resolved in Sentry |
| `User has no primary CV with embedding` → `/admin/batch-match` (BACKEND-3H) | nightly | Expected user state was logged as exception → Sentry + WhatsApp error alert every night | ✅ Downgraded to info-level skip |
| Gemini `ClientError` quota → scrape trigger (BACKEND-1K) | 734 | Double-report: app handles it via OpenRouter fallback but the SDK genai integration re-captures it | ✅ Dropped in `before_send` (real quota outages still surface via QuotaExhaustedError) |
| WhatsApp webhook Read/ConnectTimeout (BACKEND-8/34/X) | ~1,065 | All inside the Jun 21–22 WAHA outage window; quiet since | No action — matches the WAHA flapping finding (1.7) |
| `jobs/ingest` SSL EOF / connection errors (BACKEND-3V/43/3C/3D) | ~57 | External aggregator fetch flakiness, ongoing low-level | Left open — retry noise, revisit if volume grows |
| Frontend `API 503 /auth/otp/request` (FRONTEND-3) | 3 users | **Real users failed to log in during the WAHA outage** | Left open — this is the concrete case for the email-OTP fallback (3.3 #5) |

⚠️ **Config finding from BACKEND-1K**: the Gemini free-tier quota for
`gemini-2.0-flash` reports **limit: 0** — Google no longer grants free-tier
requests for this model, so every `gemini_direct` call fails into the
OpenRouter fallback (which works, and is now ai_cache-backed). Either enable
billing on the Google AI project or change `GEMINI_BATCH_MODEL` to a
free-tier-eligible model; as-is the direct path is dead weight that adds one
failed round-trip of latency per uncached call.
