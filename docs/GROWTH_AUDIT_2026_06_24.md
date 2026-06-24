# ZedApply Growth Automation & Engagement Audit
**Date:** 2026-06-24  
**Scope:** Notifications, n8n, referrals, SEO, retention, social distribution, WAHA

---

## Executive Summary

ZedApply has a **production-grade notification stack** (email via Resend, WhatsApp via WAHA, web push via VAPID) but several **critical gaps** were blocking frequent WhatsApp job matches and growth automation. This audit identified root causes, implemented safe fixes, and delivered infrastructure for behavior-based content automation prioritizing **WhatsApp + Facebook over TikTok** for Zambia conversion.

### Fixes implemented in this PR
| Fix | Impact |
|-----|--------|
| Broken referral link `/m/invite` → `/auth?ref=` | Referral clicks from digests now work |
| Weekly digest backend (`alert_frequency=weekly`) | Users selecting weekly alerts now receive digests |
| n8n timezone `Africa/Lusaka` on daily digest | Digests fire at 07:00 CAT, not 09:00 |
| Growth insights API `/admin/growth/insights` | Behavior-based social content from DB |
| Retention campaigns (3d/7d/14d/30d) | Inactive user re-engagement |
| SEO location + category landing pages | 17 new indexed URLs |
| 4 new n8n workflow templates | Weekly digest, insights, retention, referral |

---

## 1. Critical Issues Report

| # | Issue | Root Cause | Impact | Fix |
|---|-------|------------|--------|-----|
| C1 | Duplicate WhatsApp digests | `MW5KETbBdrAOk04y` + `XAmpEqMqahFa6uOI` still active on prod | Users get 2+ messages/day | **Deactivate** legacy workflows (human checklist in RUNBOOK_N8N_DIGEST_DEDUP.md) |
| C2 | Weekly alerts never sent | `daily_digest.py` only queried `alert_frequency=daily` | Users on weekly setting get nothing | **Fixed** — `run_email/whatsapp_weekly_digest` + Monday n8n |
| C3 | Broken referral link in digest | `https://zedapply.com/m/invite?ref=` — page doesn't exist | Zero referral conversions from digests | **Fixed** → `/auth?ref=` |
| C4 | Digest fires at 09:00 CAT | n8n cron `0 7 * * *` without timezone on UTC server | Misses morning window; quiet hours edge cases | **Fixed** — `timezone: Africa/Lusaka` |
| C5 | Free tier no WhatsApp digests | `whatsapp_digest_allowed()` requires Starter+ | Free users never get match WhatsApp | By design — free gets email + manual `matches` command |
| C6 | WAHA session not WORKING | Session revoked or container restart without bootstrap | All WhatsApp 503 | `POST /admin/waha/bootstrap-session` or backend restart |
| C7 | `scrape_targets_cron_hourly` broken | Wrong URL + JWT vs API key auth | Hourly scrape targets never trigger | Needs backend auth fix (separate PR) |

---

## 2. Engagement Audit Report

### Daily Match Digest — **Functional (with caveats)**

| Component | Status | Evidence |
|-----------|--------|----------|
| Backend logic | ✅ Complete | `apps/backend/app/services/daily_digest.py` |
| n8n scheduler | ✅ Active | `infra/n8n/daily_digest_dual_channel.json` (`j6U2CDRZi0FI5G32`) |
| Email channel | ✅ Resend | `send_daily_digest_email()` |
| WhatsApp channel | ✅ WAHA | `send_whatsapp_message()` — Starter+ only |
| Dedup ledger | ✅ | `user_notifications` table (90-day prune) |
| Interview reminders | ✅ | 48h upcoming in digest |
| Weekly preference | ✅ **Now fixed** | Was stubbed; backend + n8n added |

**Selection criteria:** Top 3 matches ≥ `min_match_score` (default 50), not previously sent on any channel.

### Why you may not receive frequent WhatsApp job matches

1. **Tier gating** — WhatsApp scheduled digests require **Starter+** (`notification_channels.py`)
2. **Channel preference** — Must set `preferred_notification_channel` to `whatsapp` or `both`
3. **Verification** — `whatsapp_verified` must be true (set on OTP verify)
4. **Alert frequency** — Must be `daily` or `weekly` (not `muted`)
5. **Quiet hours** — Default 20:00–07:00 CAT suppresses WhatsApp sends
6. **Dedup** — Jobs already in `user_notifications` won't re-send for 90 days
7. **Score floor** — Matches below 50% excluded from digest
8. **Duplicate n8n** — Legacy `send-notifications` may compete (deactivate)
9. **Free tier** — Only email digest + manual `matches` WAHA command

### Auto-match notifications (12h cron)

| Tier | Cadence | Channel |
|------|---------|---------|
| Free | None (manual only) | Email on manual trigger |
| Starter | 24h | Email + WhatsApp when new credits |
| Professional | 12h | Email + WhatsApp when new credits |
| Super Standard | 12h | Email + WhatsApp when new credits |

Web push fires instantly for matches **≥ 85%** (`HIGH_MATCH_PUSH_THRESHOLD`).

### User retention — **Now implemented**

| Tier | Trigger | Channels |
|------|---------|----------|
| 3 days inactive | Daily 10:00 CAT | Email + WhatsApp |
| 7 days | Daily 10:00 CAT | Email + WhatsApp |
| 14 days | Daily 10:00 CAT | Email + WhatsApp |
| 30 days | Daily 10:00 CAT | Email + WhatsApp |

Activity proxy: `max(last_notification_at, last_auto_match_at, updated_at, created_at)`.

---

## 3. Notification Audit Report

| Channel | Status | Provider | Scheduled | Instant |
|---------|--------|----------|-----------|---------|
| Email digest | ✅ | Resend | 07:00 daily, Monday weekly | OTP, billing, welcome |
| WhatsApp digest | ✅ | WAHA | 07:00 daily, Monday weekly | OTP, commands, retention |
| Web push | ✅ | VAPID | — | ≥85% match score |
| SMS | ❌ Not implemented | — | — | — |
| In-app inbox | ✅ | Supabase | — | Push mirror, tier_expiry, invoice |
| Admin broadcast | ✅ | VAPID | Hourly dispatch | Manual campaign |

### Notification trigger rates (not % of jobs)

Notifications are **user-event-driven**, not job-event-driven:

| Trigger | Min score | Max jobs/msg | Who |
|---------|-----------|--------------|-----|
| Daily digest | 50 | 3 | `alert_frequency=daily` |
| Weekly digest | 50 | 3 | `alert_frequency=weekly` (Mondays) |
| Auto-match cron | Credited matches | 3 WA / 5 email | Paid tiers |
| Web push | 85 | 1 per match | Push subscribers |
| Retention | 50 | 3 | Inactive users |

**Estimated coverage:** ~15–25% of active jobs appear in at least one user's digest per day (depends on CV quality and match scores). Jobs below 50% match any user are never notified.

### Failure points

| Failure | Symptom | Mitigation |
|---------|---------|------------|
| WAHA session down | OTP/digest 503 | Bootstrap session endpoint |
| Resend domain unverified | Email 503 | Verify vergeo.company in Resend |
| VAPID not configured | Push skipped silently | Set keys per WEB_PUSH_VAPID.md |
| `RESEND_API_KEY` unset | Email no-op | Configure in OCI .env |
| Quiet hours | WhatsApp skipped counter++ | Expected behavior |
| Legacy n8n duplicate | Double digest | Deactivate MW5KETbBdrAOk04y |

---

## 4. SEO Audit Report

### Before this PR
| Feature | Status |
|---------|--------|
| Sitemap (jobs + static) | ✅ |
| JobPosting JSON-LD | ✅ |
| robots.txt | ✅ |
| Location landing pages | ❌ |
| Category landing pages | ❌ |
| Companies in sitemap | ❌ |

### After this PR
| URL pattern | Count | Schema |
|-------------|-------|--------|
| `/jobs/locations/{city}` | 10 | CollectionPage + ItemList |
| `/jobs/categories/{slug}` | 7 | CollectionPage + ItemList |

**Cities:** Lusaka, Kitwe, Ndola, Livingstone, Kabwe, Chipata, Solwezi, Mansa, Kasama, Remote  
**Categories:** NGO, Graduate, Accounting, Engineering, Government, Remote, Internship

All pages pull live job data, auto-update hourly, include internal links, and are in sitemap.

---

## 5. Referral Audit Report

### Status: **Complete (core) + Partial (advanced)**

| Feature | Status |
|---------|--------|
| Unique referral codes | ✅ `users.referral_code` |
| Signup attribution | ✅ `?ref=` → `referral_events` |
| CV qualify milestone | ✅ |
| Paid reward (+5 matches) | ✅ |
| Match share cards `/m/{token}` | ✅ |
| Profile referral dashboard | ✅ |
| Weekly referral nudge | ✅ **New** |
| Anti-fraud (self-referral, dedup) | ✅ Basic |
| Device/IP fingerprinting | ❌ |
| User-facing rewards ledger | ❌ Admin only |
| Admin API OpenAPI coverage | ❌ |

### Referral mechanics
- **Signup:** `signed_up` event, `referred_by_user_id` set
- **CV upload:** `qualified` (no reward)
- **First paid sub:** `rewarded` → +5 bonus matches
- **Milestones:** 10 signups → +2 matches; 5 paid → K50 cash; 20 signups → 1mo Starter

---

## 6. n8n Workflow Audit Report

**MCP status:** n8n-mcp requires authentication — inventory from repo exports + docs.

### Existing workflow inventory (22 files)

| Category | Workflow | Active? | Action |
|----------|----------|---------|--------|
| Heartbeat | `heartbeat_workflow.json` | ✅ Keep | Supabase 6h ping |
| Scrape | `job_scraper.json` | ✅ Keep | 12h job ingest |
| Scrape | `scrape_targets_cron_hourly.json` | ❌ Broken | Fix auth + URL |
| Scrape | `tender_scraper_daily.json` | ✅ Keep | Daily tender pipeline |
| Enrich | `deep_enrich_cron_6h.json` | ❌ Deactivate | Redundant with post-ingest |
| Match | `match_cron_every_12h.json` | ✅ Keep | Auto-match |
| Match | `nightly_match_batch_02_00.json` | ✅ Keep | Batch re-match |
| Digest | `daily_digest_dual_channel.json` | ✅ Keep | Canonical 07:00 |
| Digest | `notification_digest_every_24h.json` | ❌ **DEACTIVATE** | Duplicate |
| Digest | `daily_digest_workflow.json` | ❌ **DEACTIVATE** | Orphan |
| Digest | `weekly_digest_dual_channel.json` | 🆕 Import | Monday weekly |
| Billing | `subscription_expiry_daily.json` | ✅ Keep | Tier downgrade |
| Billing | `subscription_renewal_reminder*.json` | ✅ Keep (one) | Dedup files |
| Alerts | `review_queue_alert_hourly.json` | ✅ Keep | Admin WAHA |
| Alerts | `sentry_whatsapp_alert.json` | Import | Sentry → WAHA |
| Admin | `admin_notifications_dispatch.json` | Import | Broadcast push |
| Maintenance | `user_notifications_prune_weekly.json` | Optional | pg_cron handles |
| Chat | `bwana_chat_pipeline.json` | Optional | Legacy if in-process |
| Growth | `growth_insights_content_daily.json` | 🆕 Import | Behavior content |
| Growth | `user_retention_daily.json` | 🆕 Import | Winback |
| Growth | `referral_weekly_digest.json` | 🆕 Import | Referral nudge |

### Missing workflows (roadmap)

| Workflow | Priority | Complexity |
|----------|----------|------------|
| Job deadline reminders (7d/3d/1d/0d) | P1 | Medium — needs job webhook trigger |
| Facebook Group auto-post | P1 | Medium — Graph API + page token |
| WhatsApp Channel publish | P1 | Medium — WAHA channel API |
| Per-job social content on ingest | P2 | High — OpenRouter + Canva API |
| TikTok script generation | P3 | Low — text only first |
| Video generation (Reels/Shorts) | P4 | High — cost + tooling |

---

## 7. 90-Day Growth Roadmap

### Month 1 — Conversion loops (WhatsApp + Facebook)
| Week | Deliverable | Expected impact |
|------|-------------|-----------------|
| 1 | Deactivate duplicate n8n digests; deploy this PR | +20% digest reliability |
| 2 | Wire Facebook Group posting to `growth_insights` hooks | +500 visits/mo |
| 3 | WhatsApp Channel automation for new jobs | +300 registrations/mo |
| 4 | Job deadline reminder workflow | +15% application rate on closing jobs |

### Month 2 — SEO + retention scale
| Week | Deliverable | Expected impact |
|------|-------------|-----------------|
| 5-6 | Expand SEO pages (skills, industries) | +1000 organic visits/mo |
| 7 | A/B test retention message copy | +10% reactivation |
| 8 | Referral rewards user-facing ledger | +25% referral signups |

### Month 3 — Content factory
| Week | Deliverable | Expected impact |
|------|-------------|-----------------|
| 9-10 | Daily career tips content (OpenRouter) | Brand awareness |
| 11 | Behavior insights auto-posting ("127 applied for accounting") | Viral shares |
| 12 | TikTok script pipeline (text → manual post) | Awareness only |

---

## 8. Quick Wins (under 1 day) — DONE or checklist

- [x] Fix referral link in digest
- [x] Implement weekly digest backend
- [x] Add n8n timezone Africa/Lusaka
- [x] Growth insights API
- [x] SEO location/category pages
- [ ] Deactivate `MW5KETbBdrAOk04y` on prod n8n (human)
- [ ] Deactivate `XAmpEqMqahFa6uOI` on prod n8n (human)
- [ ] Import 4 new n8n workflows

---

## 9. High Impact Features (under 7 days)

| Feature | Business objective | Traffic | Registrations | Complexity | Cost |
|---------|-------------------|---------|---------------|------------|------|
| Facebook Group auto-post | Conversion | +800/mo | +50/mo | Medium | $0 |
| WhatsApp Channel jobs | Conversion | +500/mo | +80/mo | Medium | $0 |
| Job deadline reminders | Applications | +200/mo | +30/mo | Medium | $0 |
| Behavior insights posting | Viral reach | +1000/mo | +40/mo | Low | $0 |
| Onboarding email drip | Activation | — | +60/mo | Medium | Resend free tier |

---

## 10. Long-Term Competitive Advantages

1. **Behavior-based content** — "127 people applied for accounting jobs" beats reposting adverts
2. **WhatsApp-native growth loop** — Digest → Reply 1/2/3 → Apply → Share match card
3. **AI match scoring as social proof** — "87% match at Zambeef" in share cards
4. **Programmatic SEO at scale** — Every city × category × skill combination
5. **Referral + match share viral loop** — `/m/{token}` → blurred preview → signup
6. **Zambia-specific labour market insights** — Hiring trends content no competitor has

---

## Phase 2–3: Content Factory Architecture (not fully built)

### Recommended job → content pipeline

```
Job ingested → POST /jobs/ingest
    → n8n webhook (new)
    → OpenRouter: generate platform-specific copy
    → Store in media_library table (new migration needed)
    → Schedule posts via deadline dates
    → Publish: Facebook Groups > WhatsApp Channel > LinkedIn > X
```

### Behavior → content pipeline (implemented)

```
Daily 09:00 CAT → GET /admin/growth/insights
    → content_hooks[] with headlines + CTAs
    → n8n Format Social Posts node
    → [Wire platform posting nodes]
```

**Priority:** WhatsApp Channels + Facebook Groups before TikTok/Canva/video.

---

## Revenue-Aware Growth Priority Stack

1. SEO (location/category pages — **shipped**)
2. WhatsApp growth loops (digest, retention, referral — **shipped**)
3. Referral growth loops (weekly nudge — **shipped**)
4. Social media automation (insights API — **shipped**, posting nodes — **wire**)
5. Content marketing (career tips — **roadmap**)
6. User retention (4-tier winback — **shipped**)
7. Email automation (weekly digest — **shipped**)
8. Community building (Facebook Groups — **next**)

---

## Files changed in this PR

| Area | Files |
|------|-------|
| Digest fixes | `daily_digest.py`, `daily_digest_dual_channel.json` |
| Growth API | `admin_growth.py`, `growth_insights.py`, `user_retention.py` |
| SEO | `seo-locations.ts`, `seo-categories.ts`, `SeoJobsLanding.tsx`, location/category pages, `sitemap.ts` |
| n8n | 4 new workflow JSON files |
| Tests | `test_daily_digest.py`, `test_growth_automation.py` |
| OpenAPI | `docs/openapi.yaml` |
