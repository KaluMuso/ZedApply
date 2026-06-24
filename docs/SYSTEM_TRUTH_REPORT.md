# SYSTEM TRUTH REPORT — ZedApply Notifications & Automation

**Generated:** 2026-06-24 (Wave 1 stabilization)  
**Purpose:** Single source of truth before multi-agent growth execution.  
**WAHA:** Canonical WhatsApp transport (`apps/backend/app/services/whatsapp.py`).

---

## 1. Canonical notification pipelines (ONE per channel)

| Channel | Canonical path | Cron / trigger | Dedup |
|---------|----------------|----------------|-------|
| **Email daily digest** | `daily_digest.run_email_daily_digest` | n8n `daily_digest_dual_channel.json` 07:00 | `user_notifications.email_digest` |
| **WhatsApp daily digest** | `daily_digest.run_whatsapp_daily_digest` | Same n8n 07:00 | `user_notifications.whatsapp_daily_digest` |
| **Email weekly digest** | `daily_digest.run_email_weekly_digest` | n8n `weekly_digest_dual_channel.json` Mon 08:00 CAT | Same ledger channels |
| **WhatsApp weekly digest** | `daily_digest.run_whatsapp_weekly_digest` | Same weekly n8n | Same ledger channels |
| **Auto-match WhatsApp** | `matches._send_due_digest` | n8n `match_cron_every_12h.json` | `user_notifications.whatsapp_auto_match` |
| **Auto-match email** | `matches._send_due_digest` / `_run_matching_task` | 12h cron + manual trigger | `user_notifications.email_auto_match` |
| **Web push (≥85)** | `notifications.notify_high_match_web_pushes` | cron-tick, manual trigger, CV upload | per subscription endpoint |
| **OTP WhatsApp** | `otp` → `send_whatsapp_otp` | On auth request | cooldown table |
| **OTP / transactional email** | Resend via `email.py` | On events | idempotency keys |
| **WhatsApp Channel publish** | `channel_publisher` (Wave 2) | Post-ingest + behavioral cron | `channel_publish_log` |

### INACTIVE / MUST NOT RUN (duplicate)

| Workflow | n8n ID | Action |
|----------|--------|--------|
| Notification Digest Every 24h | `MW5KETbBdrAOk04y` | **DEACTIVATE** |
| Daily Match Digest orphan | `XAmpEqMqahFa6uOI` | **DEACTIVATE** |
| Deep Enrich Cron 6h | `9szi5Hx0EGCrDo8P` | **DEACTIVATE** if post-ingest ON |
| Duplicate Supabase Heartbeat | `Gun5al1RkCKPSlfW` | **DEACTIVATE** |
| `behavioral_social_hooks_daily.json` (operator-only) | — | **REPLACE** with `behavioral_content_engine_v2.json` |

---

## 2. Tier gating truth (`notification_channels.py`)

| Tier | Email digest | WhatsApp digest | Auto-match cron | Web push |
|------|--------------|-----------------|-----------------|----------|
| **free** | Yes (if email channel) | **No** | **No** (excluded in cron-tick) | Yes if subscribed |
| **starter** | Yes | Yes (if verified + channel) | Yes | Yes |
| **professional** | Yes | Yes | Yes (12h cadence) | Yes |
| **super_standard** | Yes | Yes | Yes (12h cadence) | Yes |

WhatsApp digest requires: `subscription_tier ∈ PAID_TIERS`, `whatsapp_verified=true`, `preferred_notification_channel ∈ {whatsapp, both}`, valid phone.

`validate_channel_update` rejects whatsapp/both on free tier at settings PATCH.

---

## 3. `alert_frequency` truth

| Value | Backend behavior (post Wave 1–2) |
|-------|----------------------------------|
| `daily` | 07:00 email + WA digest crons |
| `weekly` | Monday 08:00 CAT weekly digest crons |
| `muted` | No scheduled digests |

**DB flag `notify_product_updates`:** stored, **no sender** (dead preference).

---

## 4. Jobs that NEVER trigger user notifications

A job row alone never notifies. Excluded from match pool entirely when:

- `is_active = false`
- `is_review_required = true` (until cleared)
- `embedding IS NULL`
- `closing_date < today`
- RPC composite score &lt; 35

Never reaches digest when score &lt; `min_match_score` (default 50).

**Ingest → zero notifications.** Only matching + digest/cron paths notify.

---

## 5. WAHA connectivity checks

| Check | Endpoint / function |
|-------|---------------------|
| Health | `GET /api/v1/health` → `waha: true` |
| Session | `check_waha_health()` → session `WORKING` |
| 1:1 send | `POST {WAHA}/api/sendText` chatId `...@c.us` |
| Channel send | `POST {WAHA}/api/sendText` chatId `...@newsletter` |
| Bootstrap | `ensure_session_started` on backend startup |

Env: `WAHA_API_URL`, `WAHA_API_KEY`, `WHATSAPP_PUBLISH_CHANNEL_ID` (Wave 2).

---

## 6. DB flag mismatches fixed in execution plan

| Flag | Issue | Fix wave |
|------|-------|----------|
| `alert_frequency=weekly` | Was no-op before PR #381 | Weekly cron (done) |
| `last_active_at` | Missing | Migration 139 + activity touch |
| `notify_product_updates` | No implementation | Document only; no false promises |
| Referral admin `id` column | Wrong PK | Fixed PR #381 |

---

## Validation Gate 1

- [x] Documented single canonical path per user notification channel
- [x] Duplicate n8n workflows identified for deactivation (not deletion from repo — `recommendedActive: false`)
- [x] Tier and alert_frequency rules aligned with code
- [ ] Ops: confirm live n8n `MW5KETbBdrAOk04y` inactive (human)

**Gate 1 status: PASS** (code truth aligned; ops toggle pending).
