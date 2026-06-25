# WhatsApp Reliability Report

**Date:** 2026-06-24  
**Scope:** WAHA integration, outbound messaging, n8n workflows, admin monitoring

---

## Executive summary

Zed CV previously sent all WhatsApp messages **synchronously** via `POST /api/sendText` with at most **3 inline retries** (`delivery_retry.py`). There was **no durable queue**, **no exponential backoff**, and **no delivery receipt tracking** despite WAHA subscribing to `message.ack`.

This change introduces a **central notification queue** so every backend WhatsApp send follows:

```text
Job/Event → notification_queue → Dispatcher → waha_client.sendText → notification_receipts
```

After **7 attempts** (initial + 6 retries at 1m / 5m / 15m / 1h / 6h / 24h), failed messages move to **notification_dead_letters** and legacy **notification_failures**.

---

## Phase 1 audit findings

### Direct WAHA calls (before)

| Location | Issue |
|----------|-------|
| `whatsapp.py` | Direct `sendText` with 3× inline retry only |
| `whatsapp_channel.py` | Direct `sendText`, no retry |
| `admin_alerts.py` | Direct `sendText`, no retry |
| n8n: `sentry_whatsapp_alert.json`, `error_handler.json`, `behavioral_social_hooks_daily.json`, `bwana_chat_pipeline.json` | Bypass backend queue (still outstanding — migrate to backend endpoints) |

### Unqueued / silent failure paths

- **Retention, referral, growth loop, auto-match digests:** failures swallowed after inline retry
- **Inbound webhook commands:** uncaught WAHA errors could 500 the webhook (CORS-masked in browser)
- **Weekly digest:** no `notification_failures` dead-letter
- **Referral broadcast:** no tier/quiet-hours gating

### Existing tables (pre-change)

| Table | Role |
|-------|------|
| `user_notifications` | Dedup ledger (not a send queue) |
| `notification_failures` | Post-failure dead letter (daily digest only) |
| `channel_publish_log` | Channel/retention idempotency |

---

## Phase 2 — Queue architecture

### New tables (migration `150_notification_queue.sql`)

| Table | Purpose |
|-------|---------|
| `notification_queue` | Pending/processing/sent messages |
| `notification_attempts` | Per-attempt audit log |
| `notification_receipts` | sent / delivered / read / failed |
| `notification_dead_letters` | Exhausted retries |
| `waha_health_snapshots` | 5-minute health checks |

### Code-level flow

```mermaid
flowchart LR
  subgraph producers [Producers]
    OTP[OTP / auth]
    DIG[Digests / growth]
    BOT[Inbound webhook replies]
    ADM[Admin alerts]
    CH[Channel publish]
  end

  subgraph queue [Queue layer]
    ENQ[enqueue_notification]
    Q[(notification_queue)]
    PROC[dispatch_queue_item]
    WAHA[waha_client.waha_send_text]
  end

  subgraph tracking [Tracking]
    ATT[(notification_attempts)]
    RCP[(notification_receipts)]
    DL[(notification_dead_letters)]
  end

  producers --> ENQ --> Q --> PROC --> WAHA
  PROC --> ATT
  WAHA --> RCP
  PROC -->|max retries| DL
```

**Single WAHA send entry point:** `app/services/notification_queue/waha_client.py`

Public API unchanged for callers: `send_whatsapp_message()` now enqueues then waits for delivery (OTP, transactional). Batch crons also benefit from background drain loop.

---

## Phase 3 — Retry engine

Schedule in `constants.RETRY_DELAYS_SECONDS`:

| Attempt | Delay after failure |
|---------|---------------------|
| 2 | 1 minute |
| 3 | 5 minutes |
| 4 | 15 minutes |
| 5 | 1 hour |
| 6 | 6 hours |
| 7 | 24 hours |

Non-retryable errors (e.g. HTTP 4xx) go to dead letter immediately.

---

## Phase 4 — WAHA health monitor

- **In-process loop:** every 5 minutes (`main.py` startup)
- **Webhook:** `session.status` events trigger immediate check
- **Alerts:** email (Resend), admin WhatsApp (queued), web push to first admin user
- **Cooldown:** 1 hour between repeat alerts

---

## Phase 5 — Delivery receipts

- `message.ack` webhook handled in `webhooks.py`
- Maps WAHA ack codes → `sent` / `delivered` / `read` / `failed`
- Linked to `notification_queue.waha_message_id`

---

## Phase 6 — Admin dashboard

- **API:** `GET /admin/whatsapp/dashboard`, `POST /admin/whatsapp/queue/drain`, `POST /admin/whatsapp/health/check`
- **UI:** `/admin/whatsapp` — sent today, delivery/failure rates, retry queue, dead letters, WAHA status
- **n8n backup:** `infra/n8n/whatsapp_queue_drain.json` (every minute)

---

## Phase 7 — Safety fixes applied

| Fix | Status |
|-----|--------|
| Zero backend `sendText` outside `waha_client.py` | Done |
| Admin alerts via queue | Done |
| Channel publish via queue | Done |
| Webhook command replies wrapped in try/except | Done |
| `message.ack` + `session.status` handling | Done |
| n8n direct WAHA operator alerts | Documented — migrate separately |

---

## Success criteria mapping

| Criterion | Implementation |
|-----------|----------------|
| ≥95% delivery reliability | Exponential retry + dead-letter visibility; measure via dashboard `delivery_rate_pct` |
| Zero direct WAHA calls outside dispatcher | Enforced — grep shows only `waha_client.py` |
| Full audit trail | `notification_queue` + `notification_attempts` + `notification_receipts` |

---

## Operational runbook

1. **WAHA down:** Dashboard shows unhealthy; alerts fire. Run `POST /admin/waha/bootstrap-session` or restart backend.
2. **Retry backlog:** Check `/admin/whatsapp` retry queue; `POST /admin/whatsapp/queue/drain` or wait for 60s loop.
3. **Dead letters:** Inspect `recent_dead_letters` in dashboard; fix root cause; re-send manually if needed.
4. **Apply migration:** `150_notification_queue.sql` on Supabase before deploy.

---

## Remaining follow-ups

1. ~~Migrate n8n direct WAHA workflows to backend admin endpoints~~ **Done** — `sentry_whatsapp_alert`, `error_handler`, `behavioral_social_hooks_daily`, `bwana_chat_pipeline` now call `POST /admin/whatsapp/operator-alert`
2. ~~Referral broadcast: add tier + quiet-hours gating~~ **Done** — uses `wants_whatsapp_digest` + `user_in_quiet_hours`
3. ~~Batch `wait=False` with post-send hooks~~ **Done** — retention/growth/referral use async queue; `hooks.py` logs `channel_publish_log` on successful send
4. Deprecate redundant `delivery_retry.py` for WhatsApp (queue owns retries now)
