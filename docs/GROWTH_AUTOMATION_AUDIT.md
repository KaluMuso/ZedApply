# ZedApply Growth Automation & Engagement Audit

**Date:** 2026-06-24  
**Scope:** Notifications, n8n, WhatsApp, referrals, SEO, social automation, retention  
**Companion:** `AUDIT_2026_06_24.md` (security/migrations), `infra/n8n/README.md` (workflow ops)

---

## Executive summary

ZedApply has **strong inbound automation** (job scraping, matching, daily digests) but **weak outbound growth automation** (no social posting, no WhatsApp Channel publish, no inactivity win-back). The most likely reason you are **not receiving frequent WhatsApp job matches**:

1. **Free tier** — WhatsApp digests require Starter+ (`notification_channels.py`).
2. **No instant notification on ingest** — jobs never notify; only matching + digest crons do.
3. **Duplicate n8n digest** (`MW5KETbBdrAOk04y`) may cause dedup confusion; legacy workflow should stay **inactive**.
4. **Weekly alerts UI existed without backend** — fixed in this PR (`run_*_weekly_digest`).
5. **CV upload skipped web push** — fixed in this PR.
6. **Manual match trigger skipped WhatsApp** — fixed in this PR.
7. **Renewal reminder email had duplicate function definitions** — fixed (cron was broken at runtime).
8. **Semantic scoring** — see `AUDIT_2026_06_24.md` C1; polluted matches reduce perceived relevance.

**Priority for Zambia conversion:** WhatsApp Channels + Facebook Groups + behavioral DB content **before** TikTok.

---

## 1. Critical issues report

| ID | Issue | Root cause | Impact | Fix |
|----|-------|------------|--------|-----|
| C-ENG-1 | Weekly job alerts did nothing | UI saved `alert_frequency=weekly`; no cron | Users think they're subscribed; get silence | **Fixed:** weekly digest endpoints + n8n export |
| C-ENG-2 | Renewal reminder cron broken | Duplicate `send_renewal_reminder_email` in `email.py` | Paid users miss renewal emails | **Fixed:** rename second fn; use `renewal_reminders.py` |
| C-ENG-3 | CV upload no push | `run_on_demand_match_for_user` didn't call push | High matches after upload invisible | **Fixed:** `batch_matching.py` |
| C-ENG-4 | Manual match no WhatsApp | `_run_matching_task` email-only | WhatsApp-preference users miss instant matches | **Fixed:** `matches.py` |
| C-ENG-5 | Legacy digest still active (prod) | `MW5KETbBdrAOk04y` not deactivated | Double messages or dedup races | **Ops:** deactivate per `RUNBOOK_N8N_DIGEST_DEDUP.md` |
| C-ENG-6 | Referral admin API broken | `referral_config` PK is `reward_type`, not `id` | Admin can't edit milestones | **Fixed:** `admin_referrals.py` |
| C-REF-1 | Admin referral payout type | `reward_id: int` vs UUID | Mark-paid 404 | **Fixed:** string UUID path param |
| C-MATCH-1 | Linear semantic scoring | Migration ordering (see AUDIT) | Low-relevance jobs in digests | New migration `136+` (needs approval) |

---

## 2. Engagement audit report

### Daily match digest — **functioning** (with caveats)

| Component | Status | Evidence |
|-----------|--------|----------|
| Backend | OK | `daily_digest.py`, 07:00 batch, top 3 jobs, dedup ledger |
| n8n | OK | `daily_digest_dual_channel.json` → `j6U2CDRZi0FI5G32` |
| Email template | OK | Resend `send_daily_digest_email` |
| WhatsApp template | OK | `format_daily_digest_message` via WAHA |
| Weekly variant | **Was missing** | **Added** `run_email_weekly_digest`, `run_whatsapp_weekly_digest` |

**Gates:** `alert_frequency=daily`, `min_match_score≥50`, channel prefs, tier (WhatsApp), quiet hours, `user_notifications` dedup.

### WhatsApp match notifications — **partial**

| Path | Works? | Notes |
|------|--------|-------|
| 07:00 daily digest | Yes | Starter+, verified |
| 12h cron auto-match | Yes | When new credits in tick |
| CV upload | Digest no; push **now yes** | No immediate WA digest on upload |
| Manual `/matches/trigger` | Email + WA **now yes** | Was email-only |
| OTP / payments | Yes | Separate flows |
| **WhatsApp Channel publish** | **No** | Inbound scrape only |

### SMS — **not implemented** (by design, `SCOPE_LOCK_2026_06.md`)

### Email — **functioning**

Resend: OTP, welcome, daily/weekly digest, auto-match, renewal, invoice, employer consent.

### Push (Web Push) — **functioning for score ≥ 85**

Requires VAPID + subscription. Now fires on CV upload credit path.

### % of jobs triggering notifications

**~0% on ingest.** Notifications are **user×job** after matching:

```
P(notify) ≈ P(eligible job) × P(score≥50) × P(user CV+embedding) × P(channel+tier) × P(not deduped) × P(quota)
```

Most jobs never notify any user. Typical user sees **≤3 jobs/day** on digest channels.

---

## 3. Notification audit report

### Failure points

| Failure | Symptom | Mitigation |
|---------|---------|------------|
| WAHA not WORKING | 503 on OTP/digest | `bootstrap_waha_session`, health check |
| Quiet hours | WA skip | Expected; no retry queue |
| Resend domain unverified | 503 email OTP | Verify vergeo.company |
| `cron-tick` limit 100 | User starvation | Raise limit or paginate cron |
| Dedup before send (legacy GET) | Missed retries | Use POST canonical digest only |
| ADMIN_API_KEY ≠ INGEST_API_KEY | 401 on crons | `RUNBOOK_N8N_ADMIN_AUTH.md` |

### Recommended ops checklist

1. Deactivate `MW5KETbBdrAOk04y` and `XAmpEqMqahFa6uOI`.
2. Import `weekly_digest_dual_channel.json` (Monday 08:00 CAT).
3. Import `behavioral_social_hooks_daily.json` (operator WAHA preview).
4. Confirm `GET /api/v1/health` → `waha: true`, `resend_configured: true`.

---

## 4. SEO audit report

### Before this PR

- Dynamic sitemap (jobs only)
- Per-job JobPosting JSON-LD
- No location/category landing pages

### After this PR

- **9 location hubs:** `/jobs/location/{slug}` (Lusaka, Kitwe, …)
- **7 category hubs:** `/jobs/category/{slug}` (NGO, graduate, …)
- CollectionPage JSON-LD on hubs
- Sitemap entries for all hubs

### Still missing

- BreadcrumbList schema
- Sitemap index when jobs > 50k
- Tender SEO pages in sitemap
- Programmatic blog/content pages

---

## 5. Referral audit report

### Exists

- Codes, signup attribution, +5 matches on first paid, milestones (`referral_config`, `referral_rewards`)
- Profile card, `?ref=` capture, match share viral loop
- Admin tab (now fixed)

### Missing

- User rewards dashboard (RLS exists, no API/UI)
- Weekly referral WhatsApp campaign (spec in Phase 4)
- Click tracking (only signup attribution)
- OpenAPI for admin referral routes

---

## 6. n8n workflow audit report

**MCP unavailable** — inventory from repo exports + `infra/n8n/README.md`.

### Inventory (20 workflows in repo)

| Category | Workflow | Active (prod) | Action |
|----------|----------|---------------|--------|
| **Keep** | Supabase Heartbeat | Yes | Keep one; deactivate duplicate `Gun5al1RkCKPSlfW` |
| **Keep** | Daily Digest dual channel | Yes | Canonical |
| **Keep** | Match Cron 12h | Yes | Auto-match |
| **Disable** | Notification Digest 24h | **Yes (dup)** | **Deactivate** |
| **Disable** | Daily Match Digest orphan | Varies | Deactivate |
| **Keep** | Job Scraper | Yes | Ingest |
| **Disable** | Deep Enrich Cron 6h | Yes (dup) | Deactivate if post-ingest ON |
| **Keep** | Bwana Chat | Yes | In-process preferred |
| **Keep** | Subscription renewal/expiry | Yes | Billing |
| **Keep** | Tender scraper | Yes | Tenders |
| **Import** | Admin notifications dispatch | No | Activate for broadcasts |
| **Import** | Sentry → WhatsApp | No | Ops alerts |
| **Import** | Review queue alert | No | Backlog alerts |
| **New** | Weekly digest | No | **Import this PR** |
| **New** | Behavioral social hooks | No | **Import when ready** |

### Missing automations (priority)

1. Job deadline reminder posts (7d/3d/1d/0d) — Phase 2
2. WhatsApp Channel auto-publish — Phase 4
3. Inactivity win-back (3/7/14/30d) — Phase 8
4. Referral weekly campaign — Phase 4
5. Facebook Group cross-post — Phase 2

### Duplicates to merge/split

- **Merge conceptually:** legacy digest + daily digest → keep canonical only
- **Split:** job scraper vs content factory (future separate workflow)

---

## 7. 90-day growth roadmap

### Month 1 — Conversion loops (WhatsApp + Facebook + SEO)

| Week | Deliverable | Expected impact |
|------|-------------|-----------------|
| 1 | Deactivate dup n8n digests; weekly digest live; behavioral hooks cron | Fix silent weekly users; daily social copy |
| 2 | WhatsApp Channel publish node (WAHA `@newsletter`) | +20–40% click-through vs 1:1 digests |
| 3 | Facebook Group auto-post (n8n + Meta API or manual assist) | Registrations from existing Zambian job groups |
| 4 | Location/category SEO index in GSC | +15–25% organic job page impressions |

### Month 2 — Behavioral content + retention

| Week | Deliverable |
|------|-------------|
| 5–6 | n8n content from `GET /admin/growth-insights` → Channel + FB |
| 7 | Inactivity detection (`last_active_at`) + 3/7/14d nudges |
| 8 | Referral weekly WhatsApp + dashboard |

### Month 3 — Scale content (lower priority for ZM)

| Week | Deliverable |
|------|-------------|
| 9–10 | Job deadline campaign scheduler |
| 11 | TikTok/Reels script generation (awareness only) |
| 12 | A/B test digest copy; measure application rate |

---

## 8. Quick wins (< 1 day) — **implemented in this PR**

- [x] Fix renewal email duplicate function
- [x] Web push on CV upload
- [x] WhatsApp on manual match trigger
- [x] Weekly digest backend + n8n export
- [x] Referral admin API fix
- [x] SEO location/category pages + sitemap
- [x] `GET /admin/growth-insights` for behavioral posts
- [x] n8n `behavioral_social_hooks_daily.json` (operator preview)

## 9. High impact (< 7 days) — **recommended next**

| Feature | Complexity | Cost |
|---------|------------|------|
| Deactivate legacy n8n digest (ops) | Low | $0 |
| WhatsApp Channel publish workflow | Medium | $0 (WAHA) |
| Facebook Group posting (manual + n8n assist) | Medium | $0 |
| Inactivity `last_active_at` + 7d nudge | Medium | $0 |
| Referral weekly WA message | Low | $0 |
| Fix semantic scoring migration | Medium | $0 |

## 10. Long-term competitive advantages

1. **Behavioral labor-market content** from live DB (not job reposts)
2. **WhatsApp-native growth loop** (Channel + digests + referrals)
3. **AI-matched digests** vs generic job boards
4. **Programmatic SEO** for every Zambian city + category
5. **Referral + match-share viral loop** tied to applications

---

## Phase 2–8 status (honest)

| Phase | Status |
|-------|--------|
| 2 Turn jobs into content | **Not built** — requires Canva/video APIs ($) |
| 3 AI content factory | **Starter** — growth insights API + n8n hooks |
| 4 WhatsApp growth engine | **Partial** — 1:1 digests yes; Channel publish no |
| 5 Referral system | **Mostly built** — needs weekly campaign + dashboard |
| 6 TikTok engine | **Not built** — defer per Zambia strategy |
| 7 SEO automation | **Started** — location/category hubs |
| 8 Retention engine | **Not built** — no inactivity crons |

---

## Why you're not getting frequent WhatsApp matches — checklist

1. Is your tier **Starter+**? Free = no WhatsApp digest.
2. Is **WhatsApp verified** in settings?
3. Is channel **whatsapp** or **both**?
4. Is **alert frequency** daily (not muted)?
5. Do you have a **primary CV** with embedding?
6. Are matches **≥50** score? (Check `/matches`)
7. Is WAHA **WORKING**? (`/api/v1/health`)
8. Are you in **quiet hours**?
9. Have jobs already been **deduped** in `user_notifications`?
10. Is **auto_match_enabled** on for mid-day credits?

---

## Revenue-aware growth priority (organic)

1. SEO hubs (implemented)
2. WhatsApp Channel + behavioral hooks (API ready)
3. Referral weekly loop
4. Facebook Groups
5. Email weekly digest (implemented)
6. Content marketing (n8n + insights)
7. Retention nudges
8. TikTok (awareness only)

*Estimated monthly impact (conservative, after Month 1 ops): +500–2k organic visits, +50–200 registrations, +100–400 application clicks — highly dependent on Channel/FB execution.*
