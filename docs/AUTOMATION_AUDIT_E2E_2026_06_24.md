# ZedApply End-to-End Automation Audit
**Date:** 2026-06-24  
**Method:** Code-path tracing, n8n MCP live inventory, production `/health` probe  
**Branch:** `cursor/growth-audit-automation-a41f` (PR #379)

---

## Executive Summary

ZedApply runs **no Celery, APScheduler, or dedicated worker processes**. All scheduled automation is driven by **n8n crons** (primary), **Supabase pg_cron** (3 DB jobs), **FastAPI BackgroundTasks**, and **asyncio.create_task** (post-ingest enrich, WAHA bootstrap).

**Verified production state (2026-06-24):**
- `GET https://api.zedapply.com/api/v1/health` → `"status": "degraded"`, `"waha": false`, `"supabase": true`
- **WAHA is currently down** — all WhatsApp OTP, digests, retention, and referral WA messages will fail until session is restored.
- Canonical daily digest n8n workflow `FPqbH9bEsvRtg9Ay` is **active** (created 2026-06-24 after archived canonical `j6U2CDRZi0FI5G32`).
- Legacy duplicate digest `MW5KETbBdrAOk04y` is **inactive** (deactivated 2026-06-24).

**Operational Readiness Score: 72%** (see Section 7)

---

## 1. Automation Inventory Report

### 1.1 Backend — No Traditional Job Queue

| Technology | Present? | Evidence |
|------------|----------|----------|
| Celery | ❌ | No celery imports in codebase |
| APScheduler | ❌ | No apscheduler imports |
| RQ / Dramatiq | ❌ | Not in requirements.txt |
| pg_cron | ✅ | Migrations 066, 067, 104, 141 |
| n8n HTTP crons | ✅ | Primary scheduler |
| BackgroundTasks | ✅ | `admin_ingest.batch_match`, CV upload |
| asyncio.create_task | ✅ | `main.py` WAHA bootstrap, post-ingest enrich |

### 1.2 Backend Automations (Complete)

| Automation | Purpose | Trigger | Frequency | Entry Point | DB Tables | External APIs | Status |
|------------|---------|---------|-----------|-------------|-----------|---------------|--------|
| Daily email digest | Morning match roundup | n8n `FPqbH9bEsvRtg9Ay` | 07:00 CAT | `POST /admin/trigger-daily-digest-email` | users, matches, user_notifications, saved_jobs | Resend | ✅ Code complete; WAHA-independent |
| Daily WhatsApp digest | Morning WA roundup (Starter+) | n8n `FPqbH9bEsvRtg9Ay` | 07:00 CAT | `POST /admin/trigger-daily-digest-whatsapp` | same + user_notifications | WAHA | ⚠️ **Blocked when WAHA down** |
| Weekly email digest | Weekly preference users | n8n `u9Clzuvkj0EwftD6` | Mon 08:00 CAT | `POST /admin/growth/trigger-weekly-digest-email` | users, matches, user_notifications | Resend | ✅ Fixed Mon CAT check this PR |
| Weekly WhatsApp digest | Weekly WA users (Starter+) | n8n `u9Clzuvkj0EwftD6` | Mon 08:00 CAT | `POST /admin/growth/trigger-weekly-digest-whatsapp` | same | WAHA | ⚠️ WAHA-dependent |
| Auto-match cron | Tier-gated matching + instant digest | n8n `bqBV6XNPu3z3Ikx5` | Every 12h | `POST /matches/cron-tick` | users, cvs, matches, user_notifications | Supabase RPC | ✅ Active n8n |
| Legacy send-notifications | 24h `_send_due_digest` sweep | n8n `MW5KETbBdrAOk04y` | Was 24h | `POST /matches/send-notifications` | users, matches | WAHA, Resend | ✅ **Deactivated** |
| Nightly match batch | Precompute all-user matches | n8n `IwMyzMkaHmtrTKVK` | ~02:00 CAT | `POST /admin/batch-match` | match_batch_runs, matches | Supabase RPC | ✅ Active |
| High-match web push | Instant push ≥85% | Inline on credit | Immediate | `notify_high_match_web_pushes` | matches, web_push_subscriptions | VAPID | ✅ Code complete |
| Retention campaigns | 3d/7d/14d/30d re-engagement | n8n `RfUs2yt0ICOzU9vH` | 10:00 CAT daily | `POST /admin/growth/trigger-retention` | users | Resend, WAHA | ⚠️ Needs PR #379 deploy |
| Referral weekly | Monday referral nudge | n8n `l6goH0KwzDo6VyJM` | Mon 11:00 CAT | `POST /admin/growth/trigger-referral-weekly` | users, referral_* | Resend, WAHA | ⚠️ Needs PR #379 deploy |
| Growth insights | Social content hooks | n8n `vsKlRaVXksh5opku` | 09:00 CAT daily | `GET /admin/growth/insights` | jobs, matches | None | ⚠️ Needs PR #379 deploy |
| Renewal reminders | Email before period end | n8n `qyitSTjjf4o3I8Z7` | 08:00 UTC | `POST /admin/trigger-renewal-reminders` | subscriptions, billing_email_log | Resend | ✅ Active n8n |
| Subscription expiry | Downgrade expired tiers | n8n `lv8kUUl8EACscmXo` | Daily | Supabase RPC | subscriptions, users | None | ✅ Active; **no pg_cron backup** |
| Review queue alert | Admin WA when backlog high | n8n `d9LuHHfH3LSiBCT1` | Hourly | `POST /admin/check-review-queue` | jobs (review) | WAHA | ⚠️ WAHA-dependent |
| Admin broadcast dispatch | Scheduled push campaigns | n8n `lwpufBbYAKOCruGL` | Every 15m | `POST /admin/notifications/dispatch` | admin_notification_campaigns | VAPID | ✅ Active |
| Job scraper ingest | Scrape + embed jobs | n8n `rsgZLi6UAcC3lXvu` | Every 12h | `POST /jobs/ingest` | jobs, ai_cache | OpenRouter, Gemini | ✅ Active |
| Post-ingest deep enrich | Enrich after scrape | Backend inline | On ingest | `schedule_post_ingest_deep_enrich` | jobs | OpenRouter | ✅ Default ON |
| Deep enrich cron | Backlog enrich | n8n `9szi5Hx0EGCrDo8P` | Was 6h | `POST /jobs/deep-enrich-tick` | jobs | OpenRouter | ✅ **Deactivated** (intentional) |
| CV upload queue drain | Retry refused parses | Manual/cron | Unwired | `POST /admin/cv-queue/drain` | cv_upload_queue | Gemini | ⚠️ **No n8n workflow** |
| pg_cron: deactivate_expired_jobs | Archive past-deadline jobs | pg_cron | 02:30 UTC | SQL function | jobs | None | ✅ Migration 067/141 |
| pg_cron: prune caches | match_batch_runs + ai_cache | pg_cron | 02:00 UTC | SQL function | match_batch_runs, ai_cache | None | ✅ Migration 066 |
| pg_cron: prune notifications | 90d user_notifications | pg_cron | Sun 03:00 UTC | SQL + n8n `oXh2EsgmYkZWY4VL` | user_notifications | None | ✅ Dual path |
| WAHA bootstrap | Session self-heal | FastAPI startup | On boot | `main.py` asyncio task | None | WAHA | ✅ Code present |
| OTP delivery | Auth codes | User request | On demand | `/auth/otp/request` | otp_codes | WAHA, Resend | ⚠️ WAHA down |
| Payment webhooks | Tier activation + referral | DPO/Lenco POST | On payment | `/webhooks/*` | subscriptions, referrals | DPO, Lenco, WAHA | ✅ Code complete |
| Bwana chat | FAQ + escalation | WAHA webhook / n8n | On message | `/webhooks/whatsapp` or n8n | bwana_* | OpenRouter, WAHA | ✅ In-process default |

**Last execution evidence:**
- n8n workflows `FPqbH9bEsvRtg9Ay`, `u9Clzuvkj0EwftD6`, `vsKlRaVXksh5opku`, `RfUs2yt0ICOzU9vH`, `l6goH0KwzDo6VyJM` created **2026-06-24** — first scheduled runs expected **2026-06-25** morning CAT.
- Match cron `bqBV6XNPu3z3Ikx5` last n8n update **2026-06-05** — execution history not exported (check n8n UI).
- `user_notifications` delivery counts: query via new `GET /admin/automation/status` (this PR).

### 1.3 n8n Inventory (Live via MCP, 2026-06-24)

**18 ZedApply workflows found.** Key entries:

| Workflow ID | Name | Active | Trigger | Schedule | APIs | Purpose |
|-------------|------|--------|---------|----------|------|---------|
| `FPqbH9bEsvRtg9Ay` | Daily Digest (Email + WhatsApp) | ✅ | Schedule | 07:00 CAT | FastAPI admin | Canonical morning digest |
| `u9Clzuvkj0EwftD6` | Weekly Digest | ✅ | Schedule | Mon 08:00 CAT | FastAPI growth | Weekly preference users |
| `bqBV6XNPu3z3Ikx5` | Match Cron 12h | ✅ | Schedule | 12h interval | `/matches/cron-tick` | Auto-match |
| `MW5KETbBdrAOk04y` | Notification Digest 24h | ❌ | Schedule | 24h | `/matches/send-notifications` | **Duplicate — deactivated** |
| `IwMyzMkaHmtrTKVK` | Nightly Match Batch | ✅ | Schedule | 02:00 CAT | `/admin/batch-match` | Batch precompute |
| `rsgZLi6UAcC3lXvu` | Job Scraper | ✅ | Schedule | 12h | ingest + OpenRouter | Job pipeline |
| `9szi5Hx0EGCrDo8P` | Deep Enrich Cron | ❌ | Schedule | 6h | deep-enrich-tick | Redundant — deactivated |
| `qA4Zi46MAWx3gTTL` | Supabase Heartbeat | ✅ | Schedule | 6h | Supabase RPC | Free-tier keepalive |
| `vsKlRaVXksh5opku` | Growth Insights Content | ✅ | Schedule | 09:00 CAT | `/admin/growth/insights` | Social hooks |
| `RfUs2yt0ICOzU9vH` | User Retention | ✅ | Schedule | 10:00 CAT | `/admin/growth/trigger-retention` | Re-engagement |
| `l6goH0KwzDo6VyJM` | Referral Weekly | ✅ | Schedule | Mon 11:00 CAT | `/admin/growth/trigger-referral-weekly` | Referral nudge |
| `qyitSTjjf4o3I8Z7` | Renewal Reminder | ✅ | Schedule | 08:00 UTC | `/admin/trigger-renewal-reminders` | Billing email |
| `lv8kUUl8EACscmXo` | Subscription Expiry | ✅ | Schedule | Daily | Supabase RPC | Tier downgrade |
| `lwpufBbYAKOCruGL` | Admin Notification Dispatch | ✅ | Schedule | 15m | admin notifications | Broadcast push |
| `d9LuHHfH3LSiBCT1` | Review Queue Alert | ✅ | Schedule | Hourly | check-review-queue | Ops alert |
| `oXh2EsgmYkZWY4VL` | Notifications Prune 90d | ✅ | Schedule | Weekly | Supabase | Dedup ledger cleanup |
| `TPDJ5S1HaRKZTdb1` | Bwana Chat Pipeline | ✅ | Webhook | On message | OpenRouter, WAHA | Legacy chat routing |
| `EWgTN61aOIuZov22` | Sentry → WhatsApp | ✅ | Webhook | On alert | WAHA | Ops incidents |

**Orphan / legacy (repo only or archived):**
- `j6U2CDRZi0FI5G32` — archived canonical digest (replaced by `FPqbH9bEsvRtg9Ay`)
- `XAmpEqMqahFa6uOI` — orphan daily digest export
- `Gun5al1RkCKPSlfW` — duplicate heartbeat (should stay inactive)
- `behavioral_social_hooks_daily.json` — `recommendedActive: false`; duplicate of growth insights

**Broken / unwired:**
- `scrape_targets_cron_hourly` — fixed in repo; live status unverified
- `cv_email_intake.json` — not in live MCP search (may be inactive)
- Facebook/WhatsApp Channel auto-post — **not wired** after growth insights Format node

---

## 2. Notification Audit Report

### 2.1 Email

| Notification | Trigger | Eligibility | Frequency | Delivery | Error Handling |
|--------------|---------|-------------|-----------|----------|----------------|
| Daily digest | n8n 07:00 | `alert_frequency=daily`, channel email/both, email enabled | Daily | `send_daily_digest_email` → Resend | Logs failure; counts in response stats |
| Weekly digest | n8n Mon 08:00 | `alert_frequency=weekly` | Weekly Mon CAT | Same | Same |
| Auto-match digest | cron-tick on new credits | Paid tier, not muted, 22h since last | 12–24h tier cadence | `send_match_digest_email` | try/except per user |
| Renewal reminder | n8n daily | Paid, period ends in 3d | Daily | `send_subscription_period_end_reminder_email` | billing_email_log dedup |
| Welcome / OTP | auth routes | All users | On demand | Resend | 503 on domain unverified |
| Retention | n8n 10:00 | Inactive 3/7/14/30d, not muted | Daily | `user_retention.py` | Per-user try/except |
| Referral weekly | n8n Mon 11:00 | Has referral_code | Weekly | email in retention module | Per-user try/except |
| Invoice / billing | webhooks | On payment | Event-driven | Resend | Logged |

**Duplicate risk:** Legacy `MW5KETbBdrAOk04y` deactivated — ✅ mitigated.

### 2.2 WhatsApp

| Notification | Trigger | Eligibility | Delivery Path |
|--------------|---------|-------------|---------------|
| Daily digest | 07:00 CAT | Starter+, whatsapp/both, verified, not quiet hours | `daily_digest.run_whatsapp_daily_digest` → `send_whatsapp_message` |
| Weekly digest | Mon 08:00 CAT | Same + weekly preference | Same |
| Auto-match | cron-tick | Same + new credits + not muted | `send_match_digest` |
| OTP | /auth/otp/request | Any phone | `send_whatsapp_otp` |
| Manual commands | WAHA webhook | Registered users | `webhooks.py` handlers |
| Retention / referral | growth crons | Paid tiers preferred; not muted | `send_whatsapp_message` |
| Payment confirm | Lenco/DPO webhook | Payer | `webhooks.py` |
| Review queue alert | Hourly | Admin phone | WAHA to operator |

**WAHA integration:** `app/services/whatsapp.py` — `check_waha_health()` probes session `WORKING`.  
**Production 2026-06-24:** `waha: false` — **all WA paths failing**.

**Queue processing:** No persistent WA queue — failures are logged and skipped (no retry queue).

**Deduplication:** `user_notifications` upsert on `(user_id, job_id, channel)` — 90-day cross-channel exclusion in digest selection.

### 2.3 Web Push

| Aspect | Detail |
|--------|--------|
| Trigger | Match credited with score ≥ 85 (`HIGH_MATCH_PUSH_THRESHOLD`) |
| Subscription | `web_push_subscriptions` table; `/push/subscribe` |
| VAPID | `vapid_configured: true` in prod health |
| Retry | Invalid endpoints deleted on 410/404 |
| Admin broadcast | Hourly n8n dispatch |

### 2.4 SMS

**Not implemented.** No Twilio/Africa's Talking integration. No dead SMS module found.

### 2.5 In-App Notifications

`in_app_notifications` table mirrors some events (tier_expiry, invoice, admin_broadcast, web_push). Dropdown UI on frontend.

---

## 3. WhatsApp Reliability Report

### Delivery Flow

```
Job ingested (n8n scraper)
  → embedding + store (backend)
  → match_jobs_for_user RPC (on cron-tick / digest / manual refresh)
  → credit_matches_for_cycle
  → [≥85%] notify_high_match_web_pushes (parallel)
  → [cron-tick new credits] _send_due_digest → send_match_digest → WAHA
  → [07:00 n8n] run_whatsapp_daily_digest → send_whatsapp_message → WAHA
  → user_notifications ledger upsert
```

### Failure Points

| Point | Root Cause | Impact | Severity | Fix |
|-------|------------|--------|----------|-----|
| WAHA session not WORKING | Session revoked / container | All WA fails | **P0** | `POST /admin/waha/bootstrap-session` or scan QR |
| Free tier | `whatsapp_digest_allowed()` | No scheduled WA digests | By design | Upgrade path / email fallback |
| Quiet hours 20:00–07:00 CAT | `user_in_quiet_hours` | Skip until next cron | Low | User settings |
| WAHA down during cron | No retry queue | Missed digest for that run | **P1** | Restore WAHA; no persistent queue |
| Cross-channel dedup 90d | `user_notifications` | Job won't reappear in digest | Medium | By design |
| Score floor 50 | `min_match_score` | Weak matches excluded | Low | User settings |
| Duplicate n8n digest | Two schedulers | Double messages | **P0** | ✅ Deactivated legacy |
| `alert_frequency=muted` ignored in auto-match | Bug | Muted users got auto digests | Medium | ✅ Fixed this PR |

### Reliability Score: **45%** (WAHA currently down dominates)

**Recommended improvements:**
1. Restore WAHA session immediately (P0)
2. Persist failed WA sends to a `notification_queue` table with retry (not implemented)
3. Surface WAHA status on admin dashboard (partial — `/health` + `/admin/automation/status`)
4. Alert operator when digest `failed` count > 0 (not implemented)

---

## 4. Match Digest Audit

### 4.1 Daily Digest — Decision Tree

```
n8n fires 07:00 CAT
  → run_email_daily_digest / run_whatsapp_daily_digest
  → users WHERE alert_frequency = 'daily'
  → wants_email_digest / wants_whatsapp_digest
       ├─ channel not email/both → SKIP
       ├─ free tier + whatsapp → SKIP (Starter+ required)
       ├─ whatsapp not verified → SKIP
       ├─ user_in_quiet_hours → SKIP (counted quiet_hours_skipped)
  → _select_digest_matches (RPC limit 100, min_score 50)
       ├─ job_id in user_notifications (any channel) → EXCLUDE
       ├─ take top 3
  → fetch_upcoming_interviews (48h) — can send digest with interviews only
  → send + record_digest_notifications
```

### 4.2 Weekly Digest

Same pipeline via `_eligible_weekly_users`:
- **Monday only in Africa/Lusaka** (fixed this PR — was incorrectly using UTC weekday)
- n8n fires Mon 08:00 CAT
- Top 3 matches (same as daily; `WEEKLY_DIGEST_TOP_N=5` constant exists but `_run_email_digest_for_users` uses default `DIGEST_TOP_N=3`)

### 4.3 New Match Alerts (Non-Digest)

| Path | When | What user receives |
|------|------|-------------------|
| Web push | Score ≥ 85 on credit | Instant browser push |
| Auto-match WA/email | cron-tick + new credits + 22h notification window | Up to 3 WA / 5 email matches |
| Manual `matches` WA command | User texts "matches" | Live digest via webhook |

**Muted users:** Now excluded from auto-match digests (this PR). Still receive OTP and manual commands.

### Why users may NOT receive digests

1. `alert_frequency = muted` or `weekly` on wrong day
2. Free tier (WhatsApp scheduled only)
3. Channel preference = email only (no WA)
4. `whatsapp_verified = false`
5. Quiet hours at 07:00 (edge: 5-min grace in `quiet_hours.py`)
6. No matches ≥ 50% unscented in ledger
7. All top matches already in `user_notifications` (90d)
8. WAHA down (WhatsApp only)
9. Resend domain issue (email only)
10. Growth endpoints 404 if PR #379 not deployed (weekly/retention only)

---

## 5. End-to-End Scenario Traces

### Scenario A: New Job Created

```
n8n Job Scraper → POST /jobs/ingest
  → embed job (Gemini or OpenRouter)
  → schedule_post_ingest_deep_enrich (async)
  → job row active or review queue

Next match cron (12h) OR nightly batch OR user refresh:
  → run_matching_for_user RPC
  → store_matches + credit_matches_for_cycle
  → if new credits:
       notify_high_match_web_pushes (if ≥85%)
       _send_due_digest (if notification due + not muted)

07:00 next day:
  → daily_digest selects unscented matches ≥50%
  → email + WhatsApp (if eligible)
```

**User receives:** Possibly instant push (high score), possibly mid-day auto-match WA/email, morning digest next day. **Not** instant WA for every new job.

### Scenario B: User Uploads CV

```
POST /cv/upload
  → parse + embed + store cvs
  → qualify_referral_on_cv_upload (referral milestone)
  → on-demand match OR queue if Gemini refuses

POST /matches/refresh (user triggered):
  → run_on_demand_match_for_user
  → credit + notify_high_match_web_pushes

Digest eligibility unchanged — user must pass daily/weekly + channel gates.
```

### Scenario C: Referral Registration

```
User visits /auth?ref=CODE
  → registration links referrer
  → CV upload triggers qualify_referral_on_cv_upload
  → payment webhook triggers evaluate_referral_milestones
  → Monday 11:00 referral weekly nudge (email + WA)
  → digest includes referral link in WA message
```

---

## 6. Critical Issues Report (Ranked)

| Rank | Issue | User Impact | Revenue | Growth | Status |
|------|-------|-------------|---------|--------|--------|
| 1 | **WAHA down in production** | No OTP WA, no digests, no retention WA | High — can't onboard via WA | High | **Open** — bootstrap session |
| 2 | Growth crons call undeployed endpoints | Weekly/retention/referral fail 404 | Medium | High | **Open** — deploy PR #379 |
| 3 | No WA failure retry queue | Silent missed messages | Medium | Medium | Not implemented |
| 4 | Weekly Monday UTC bug | Weekly users wrong day | Medium | Low | ✅ Fixed this PR |
| 5 | Muted users got auto-match | Unwanted messages | Low | Low | ✅ Fixed this PR |
| 6 | Canonical digest was archived | No daily digest until 2026-06-24 | High | High | ✅ Fixed via new workflow |
| 7 | Facebook/WA Channel not wired | No social distribution | Low | High | Not implemented |
| 8 | CV queue drain unwired | Stuck CVs not retried | Medium | Medium | Not implemented |
| 9 | Gemini quota exhausted in prod | Embedding may fallback | Medium | Low | `last_gemini_call_status: quota_exhausted` |
| 10 | Subscription expiry n8n-only | Missed downgrade if n8n fails | Revenue | Low | No pg_cron backup |

---

## 7. Repair Summary (This PR)

| Fix | Files |
|-----|-------|
| Weekly digest Monday uses `Africa/Lusaka` | `daily_digest.py` |
| `alert_frequency=muted` blocks auto-match digests | `matches.py`, `notification_channels.py` |
| Behavioral hooks JSON uses `content_hooks` + correct API path | `behavioral_social_hooks_daily.json` |
| `renewal_reminder.py` deprecation shim | `renewal_reminder.py` |
| Automation monitoring endpoint | `automation_health.py`, `admin_automation.py`, `main.py`, `openapi.yaml` |
| Tests | `test_automation_health.py` |
| Prior PR fixes | Referral link, weekly backend, n8n workflows, SEO, growth API |

---

## 8. Operational Readiness Score

| Subsystem | Score | Blockers to 100% |
|-----------|-------|------------------|
| Backend Automation | 85% | CV queue drain unwired; deploy growth endpoints |
| n8n | 80% | Verify scrape-targets live; wire error handler to all crons |
| WhatsApp | **40%** | WAHA down; no retry queue; no delivery receipts |
| Email | 90% | Resend configured; monitor domain verification |
| Push | 85% | VAPID configured; depends on user subscribing |
| Referral Automation | 75% | Deploy growth cron; payment milestones exist |
| User Engagement | 70% | Social auto-post not wired; retention needs deploy |

### **Overall: 72%**

**To reach 100%:**
1. Restore WAHA + add persistent notification retry queue
2. Deploy PR #379 to production API
3. Wire Facebook/WhatsApp Channel nodes after growth insights
4. Add n8n execution sync to `/admin/automation/status`
5. pg_cron backup for subscription expiry
6. n8n workflow for `cv-queue/drain`
7. SMS only if product requires it (currently N/A)

---

## 9. What Is Missing

| Capability | Status |
|------------|--------|
| SMS notifications | Not planned in code |
| Notification retry queue | Not implemented |
| WAHA delivery receipt persistence | Not implemented |
| n8n last-run in backend DB | Not implemented (use n8n UI or MCP) |
| Facebook auto-post | Workflow ends at Format node |
| TikTok / LinkedIn auto-post | Not implemented |
| Central automation_run_log table | Not implemented |
| `alert_frequency=muted` in daily_digest query | N/A — muted users filtered by frequency value |
| Duplicate heartbeat deactivation | `Gun5al1RkCKPSlfW` — verify inactive in UI |
| SEO sitemap auto-submit | Not automated |

---

## 10. Monitoring Framework (New)

**Endpoint:** `GET /api/v1/admin/automation/status` (requires INGEST or ADMIN API key)

Returns:
- Infrastructure health (Supabase, WAHA, Resend, VAPID, Redis)
- `user_notifications` counts by channel (24h / 7d)
- Latest `match_batch_runs` row
- Documented automation catalog with n8n workflow IDs
- Known gaps list

**Recommended ops checklist (daily):**
1. `curl https://api.zedapply.com/api/v1/health | jq .waha`
2. `curl -H "INGEST_API_KEY: …" https://api.zedapply.com/api/v1/admin/automation/status`
3. n8n → verify last execution success on `FPqbH9bEsvRtg9Ay`, `bqBV6XNPu3z3Ikx5`
4. Resend dashboard → delivery rate for digest emails

---

*Evidence sources: codebase trace, n8n MCP `search_workflows` + `get_workflow_details`, production health probe 2026-06-24.*
