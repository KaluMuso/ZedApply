# n8n Workflow Inventory Report

**Date:** 2026-06-24 (Wave 6)

## Active core (keep)

| Workflow | File | Function |
|----------|------|----------|
| Supabase Heartbeat | `heartbeat_workflow.json` | Free-tier keepalive |
| Daily Digest | `daily_digest_dual_channel.json` | 07:00 email + WA |
| Weekly Digest | `weekly_digest_dual_channel.json` | Mon weekly users |
| Match Cron 12h | `match_cron_every_12h.json` | Auto-match + digest |
| Job Scraper | `job_scraper.json` | Ingest |
| WA Channel Publish | `whatsapp_channel_auto_publish.json` | **NEW** deadlines + behavioral |
| Behavioral v2 | `behavioral_content_engine_v2.json` | **NEW** auto channel posts |
| Weekly Growth | `weekly_whatsapp_growth_loop.json` | **NEW** |
| Retention | `retention_engine_n8n.json` | **NEW** |
| Content Factory | `content_factory_v1.json` | **NEW** |
| Renewal / Expiry | `subscription_*` | Billing |
| Tender scraper | `tender_scraper_daily.json` | Tenders |

## Duplicate / deactivate

| Workflow | ID | Action |
|----------|-----|--------|
| Notification Digest 24h | `MW5KETbBdrAOk04y` | **OFF** |
| Daily Match Digest orphan | `XAmpEqMqahFa6uOI` | **OFF** |
| Deep Enrich 6h | `9szi5Hx0EGCrDo8P` | **OFF** if post-ingest ON |
| Duplicate heartbeat | `Gun5al1RkCKPSlfW` | **OFF** |
| Behavioral hooks (manual) | — | **OFF** → use v2 |

## ROI ranking

1. `whatsapp_channel_auto_publish` + post-ingest hook — conversion
2. `behavioral_content_engine_v2` — shareable loops
3. `weekly_whatsapp_growth_loop` — retention + referral
4. `retention_engine_n8n` — churn reduction
5. `content_factory_v1` — awareness (lower conversion than WA)

See `docs/optimized_workflow_plan.json` for merge plan.
