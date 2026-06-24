"""Automation monitoring — delivery stats and health snapshot for admin."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.api.v1.health import build_health_payload
from app.core.config import Settings

logger = logging.getLogger(__name__)

AUTOMATION_CATALOG: list[dict[str, Any]] = [
    {
        "id": "daily_digest",
        "name": "Daily Match Digest",
        "scheduler": "n8n FPqbH9bEsvRtg9Ay",
        "schedule": "07:00 CAT daily",
        "entry_points": [
            "POST /api/v1/admin/trigger-daily-digest-email",
            "POST /api/v1/admin/trigger-daily-digest-whatsapp",
        ],
        "ledger_channels": ["email_digest", "whatsapp_daily_digest"],
    },
    {
        "id": "weekly_digest",
        "name": "Weekly Match Digest",
        "scheduler": "n8n u9Clzuvkj0EwftD6",
        "schedule": "Monday 08:00 CAT",
        "entry_points": [
            "POST /api/v1/admin/growth/trigger-weekly-digest-email",
            "POST /api/v1/admin/growth/trigger-weekly-digest-whatsapp",
        ],
        "ledger_channels": ["email_digest", "whatsapp_daily_digest"],
    },
    {
        "id": "auto_match_cron",
        "name": "Auto-Match + Instant Digest",
        "scheduler": "n8n bqBV6XNPu3z3Ikx5",
        "schedule": "Every 12h",
        "entry_points": ["POST /api/v1/matches/cron-tick"],
        "ledger_channels": ["whatsapp_auto_match", "email_auto_match"],
    },
    {
        "id": "nightly_batch",
        "name": "Nightly Match Batch",
        "scheduler": "n8n IwMyzMkaHmtrTKVK",
        "schedule": "02:00 CAT",
        "entry_points": ["POST /api/v1/admin/batch-match"],
        "ledger_channels": [],
    },
    {
        "id": "high_match_push",
        "name": "High-Match Web Push",
        "scheduler": "inline on match credit",
        "schedule": "immediate when score >= 85",
        "entry_points": ["notify_high_match_web_pushes"],
        "ledger_channels": ["web_push_high_match"],
    },
    {
        "id": "retention",
        "name": "User Retention Campaigns",
        "scheduler": "n8n RfUs2yt0ICOzU9vH",
        "schedule": "10:00 CAT daily (3d/7d/14d/30d)",
        "entry_points": ["POST /api/v1/admin/growth/trigger-retention"],
        "ledger_channels": ["email_retention", "whatsapp_retention"],
    },
    {
        "id": "referral_weekly",
        "name": "Referral Weekly Nudge",
        "scheduler": "n8n l6goH0KwzDo6VyJM",
        "schedule": "Monday 11:00 CAT",
        "entry_points": ["POST /api/v1/admin/growth/trigger-referral-weekly"],
        "ledger_channels": ["email_referral_weekly", "whatsapp_referral_weekly"],
    },
    {
        "id": "renewal_reminder",
        "name": "Subscription Renewal Reminder",
        "scheduler": "n8n qyitSTjjf4o3I8Z7",
        "schedule": "08:00 UTC (10:00 CAT)",
        "entry_points": ["POST /api/v1/admin/trigger-renewal-reminders"],
        "ledger_channels": ["email_renewal_reminder"],
    },
    {
        "id": "subscription_expiry",
        "name": "Subscription Expiry Downgrade",
        "scheduler": "n8n lv8kUUl8EACscmXo",
        "schedule": "daily",
        "entry_points": ["Supabase RPC downgrade_expired_subscriptions"],
        "ledger_channels": [],
    },
    {
        "id": "pg_cron_jobs",
        "name": "Postgres pg_cron",
        "scheduler": "Supabase pg_cron",
        "schedule": "deactivate_expired_jobs 02:30 UTC; prune caches 02:00 UTC",
        "entry_points": ["deactivate_expired_jobs()", "prune RPCs"],
        "ledger_channels": [],
    },
]


def _count_by_channel(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        channel = str(row.get("channel") or "unknown")
        counts[channel] = counts.get(channel, 0) + 1
    return counts


async def fetch_notification_delivery_stats(
    supabase: Client,
    *,
    hours: int = 24,
) -> dict[str, Any]:
    """Proxy delivery volume from user_notifications ledger."""
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    week_since = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    try:
        day_res = (
            supabase.table("user_notifications")
            .select("channel, sent_at")
            .gte("sent_at", since)
            .limit(5000)
            .execute()
        )
        week_res = (
            supabase.table("user_notifications")
            .select("channel, sent_at")
            .gte("sent_at", week_since)
            .limit(10000)
            .execute()
        )
        day_rows = [r for r in (day_res.data or []) if isinstance(r, dict)]
        week_rows = [r for r in (week_res.data or []) if isinstance(r, dict)]
        return {
            "window_hours": hours,
            "last_24h_by_channel": _count_by_channel(day_rows),
            "last_24h_total": len(day_rows),
            "last_7d_by_channel": _count_by_channel(week_rows),
            "last_7d_total": len(week_rows),
        }
    except Exception:
        logger.warning("automation_health: user_notifications query failed", exc_info=True)
        return {
            "window_hours": hours,
            "last_24h_by_channel": {},
            "last_24h_total": None,
            "last_7d_by_channel": {},
            "last_7d_total": None,
            "error": "user_notifications_query_failed",
        }


async def fetch_latest_batch_run(supabase: Client) -> dict[str, Any] | None:
    try:
        res = (
            supabase.table("match_batch_runs")
            .select("id, started_at, completed_at, users_processed, matches_created, error_count")
            .order("started_at", desc=True)
            .limit(1)
            .execute()
        )
        if res.data and isinstance(res.data[0], dict):
            return res.data[0]
    except Exception:
        logger.warning("automation_health: match_batch_runs query failed", exc_info=True)
    return None


async def build_automation_status(
    supabase: Client,
    settings: Settings,
) -> dict[str, Any]:
    """Admin snapshot: infra health + delivery ledger + automation catalog."""
    health = await build_health_payload(settings)
    delivery = await fetch_notification_delivery_stats(supabase)
    latest_batch = await fetch_latest_batch_run(supabase)
    now = datetime.now(timezone.utc)

    channel_health = {
        "whatsapp": {
            "configured": health.get("waha") is not None,
            "healthy": bool(health.get("waha")),
        },
        "email": {
            "configured": bool(health.get("resend_configured")),
            "healthy": bool(health.get("resend_configured")),
        },
        "web_push": {
            "configured": bool(health.get("vapid_configured")),
            "healthy": bool(health.get("vapid_configured")),
        },
        "matching_engine": {
            "configured": bool(health.get("supabase")),
            "healthy": bool(health.get("supabase")),
        },
        "n8n": {
            "configured": True,
            "healthy": None,
            "note": "Execution history requires n8n API; verify in automation.vergeo.company",
        },
    }

    return {
        "generated_at": now.isoformat(),
        "overall_status": health.get("status"),
        "infrastructure": health,
        "channel_health": channel_health,
        "delivery_stats": delivery,
        "latest_batch_run": latest_batch,
        "automations": AUTOMATION_CATALOG,
        "known_gaps": [
            "SMS not implemented",
            "n8n last-run timestamps not stored in backend (query n8n executions)",
            "WAHA delivery receipts not persisted (check WAHA logs)",
        ],
    }
