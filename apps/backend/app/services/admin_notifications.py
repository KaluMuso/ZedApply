"""Admin broadcast Web Push campaigns — queue rows and deliver."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from supabase import Client

from app.core.config import Settings, get_settings
from app.schemas.admin_notifications import (
    AdminNotificationCreate,
    AdminNotificationCreateResponse,
    AdminNotificationDispatchResponse,
    NotificationTargetAudience,
)
from app.services.in_app_notifications import record_in_app_notification
from app.services.web_push import deliver_payload_to_user, vapid_configured

logger = logging.getLogger(__name__)

_USER_PAGE_SIZE = 500


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _should_send_immediately(scheduled_at: datetime | None, now: datetime) -> bool:
    if scheduled_at is None:
        return True
    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
    return scheduled_at <= now


_ACTIVITY_WINDOW_DAYS = 30


def _apply_audience_filter(
    query: Any,
    *,
    target_audience: NotificationTargetAudience,
    target_tier: str | None,
    segment_value: str | None,
):
    """Narrow the users query to the campaign's audience/segment."""
    seg = (segment_value or "").strip()
    if target_audience == NotificationTargetAudience.tier:
        return query.eq("subscription_tier", target_tier)
    if target_audience == NotificationTargetAudience.location:
        # Free-text location column — substring match on province/city name.
        return query.ilike("location", f"%{seg}%")
    if target_audience == NotificationTargetAudience.alert_frequency:
        return query.eq("alert_frequency", seg)
    if target_audience == NotificationTargetAudience.activity:
        cutoff = (_utc_now() - timedelta(days=_ACTIVITY_WINDOW_DAYS)).isoformat()
        if seg == "active":
            return query.gte("last_active_at", cutoff)
        # dormant: never active in the window (older or never recorded).
        return query.or_(f"last_active_at.lt.{cutoff},last_active_at.is.null")
    return query  # "all" — no filter


def _users_with_skills(supabase: Client, skills: list[str]) -> set[str] | None:
    """user_ids whose CV carries ANY of ``skills`` (by canonical name).

    Returns None when the filter is empty (no skills targeting). An empty set
    means "targeted skills, but nobody has them" — a real (empty) audience.
    """
    names = [s.strip().lower() for s in skills if s and s.strip()]
    if not names:
        return None
    try:
        srows = supabase.table("skills").select("id").in_("name", names).execute()
        skill_ids = [r["id"] for r in (srows.data or []) if isinstance(r, dict) and r.get("id")]
        if not skill_ids:
            return set()
        urows = (
            supabase.table("user_skills").select("user_id").in_("skill_id", skill_ids).execute()
        )
        return {
            str(r["user_id"]) for r in (urows.data or [])
            if isinstance(r, dict) and r.get("user_id")
        }
    except Exception:
        logger.warning("skills targeting lookup failed", exc_info=True)
        return None  # fail open — don't silently drop the whole audience


def _fetch_target_user_ids(
    supabase: Client,
    *,
    target_audience: NotificationTargetAudience,
    target_tier: str | None,
    segment_value: str | None = None,
    target_skills: list[str] | None = None,
) -> list[str]:
    skill_user_ids = _users_with_skills(supabase, target_skills or [])
    user_ids: list[str] = []
    offset = 0
    while True:
        query = supabase.table("users").select("id")
        query = _apply_audience_filter(
            query,
            target_audience=target_audience,
            target_tier=target_tier,
            segment_value=segment_value,
        )
        result = query.range(offset, offset + _USER_PAGE_SIZE - 1).execute()
        rows = result.data or []
        if not rows:
            break
        for row in rows:
            if isinstance(row, dict) and row.get("id"):
                uid = str(row["id"])
                # Skills targeting ANDs with the audience.
                if skill_user_ids is None or uid in skill_user_ids:
                    user_ids.append(uid)
        if len(rows) < _USER_PAGE_SIZE:
            break
        offset += _USER_PAGE_SIZE
    return user_ids


def _insert_recipient_rows(
    supabase: Client,
    campaign_id: str,
    user_ids: list[str],
) -> None:
    if not user_ids:
        return
    chunk_size = 200
    for start in range(0, len(user_ids), chunk_size):
        chunk = user_ids[start : start + chunk_size]
        rows = [
            {"campaign_id": campaign_id, "user_id": uid, "status": "pending"}
            for uid in chunk
        ]
        supabase.table("admin_notification_recipients").insert(rows).execute()


def _build_push_payload(campaign: dict[str, Any]) -> dict[str, Any]:
    campaign_id = str(campaign.get("id") or "")
    title = str(campaign.get("title") or "ZedApply")
    body = str(campaign.get("body") or "")
    sponsored = bool(campaign.get("is_sponsored"))
    if sponsored:
        # Ad disclosure + advertiser logo; the click routes through the tracker
        # (counts + 302 to the external advertiser URL).
        advertiser = str(campaign.get("advertiser_name") or "Sponsor")
        body = f"Sponsored · {advertiser}\n{body}".strip()
        icon = str(campaign.get("advertiser_logo_url") or "").strip() or "/icons/icon-192.svg"
        base = get_settings().public_api_url.rstrip("/")
        action_url = f"{base}/api/v1/notifications/ad/{campaign_id}"
    else:
        action_url = (campaign.get("url") or "/matches").strip() or "/matches"
        if not action_url.startswith("/"):
            action_url = f"/{action_url.lstrip('/')}"
        icon = "/icons/icon-192.svg"
    return {
        "title": title[:120],
        "body": body[:500],
        "url": action_url,
        "tag": f"admin-broadcast-{campaign_id}",
        "icon": icon,
        "badge": "/icons/icon-192.svg",
        "data": {"url": action_url, "campaign_id": campaign_id, "sponsored": sponsored},
    }


async def deliver_campaign(
    campaign_id: str,
    supabase: Client,
    *,
    settings: Settings,
) -> dict[str, int]:
    """Send pending recipient rows for one campaign."""
    campaign_res = (
        supabase.table("admin_notification_campaigns")
        .select(
            "id, title, body, url, status, is_sponsored, advertiser_name, "
            "advertiser_logo_url, click_url"
        )
        .eq("id", campaign_id)
        .limit(1)
        .execute()
    )
    rows = campaign_res.data or []
    if not rows or not isinstance(rows[0], dict):
        return {"sent": 0, "skipped": 0, "failed": 0}

    campaign = rows[0]
    if campaign.get("status") in ("completed", "cancelled"):
        return {"sent": 0, "skipped": 0, "failed": 0}

    now = _utc_now()
    supabase.table("admin_notification_campaigns").update(
        {"status": "sending", "started_at": _iso(now)}
    ).eq("id", campaign_id).execute()

    if not vapid_configured(settings):
        supabase.table("admin_notification_campaigns").update(
            {
                "status": "failed",
                "completed_at": _iso(now),
            }
        ).eq("id", campaign_id).execute()
        return {"sent": 0, "skipped": 0, "failed": 0}

    payload = _build_push_payload(campaign)
    sent_count = 0
    skipped_count = 0
    failed_count = 0
    processed_ids: set[str] = set()
    while True:
        # Processed rows leave 'pending', so re-fetching the first page drains
        # the full audience without offset drift (PostgREST caps unbounded
        # selects, which used to truncate campaigns past ~1000 recipients).
        # processed_ids guards against livelock if a status update is lost.
        pending_res = (
            supabase.table("admin_notification_recipients")
            .select("id, user_id")
            .eq("campaign_id", campaign_id)
            .eq("status", "pending")
            .order("id")
            .limit(_USER_PAGE_SIZE)
            .execute()
        )
        pending = [
            r
            for r in (pending_res.data or [])
            if isinstance(r, dict) and str(r.get("id") or "") not in processed_ids
        ]
        if not pending:
            break

        made_progress = False
        for row in pending:
            recipient_id = str(row.get("id") or "")
            user_id = str(row.get("user_id") or "")
            if not recipient_id or not user_id:
                continue
            processed_ids.add(recipient_id)
            made_progress = True
            try:
                delivery = await deliver_payload_to_user(
                    user_id, payload, supabase, settings=settings
                )
                devices = delivery.sent
                if devices > 0:
                    sent_count += 1
                    supabase.table("admin_notification_recipients").update(
                        {
                            "status": "sent",
                            "devices_sent": devices,
                            "sent_at": _iso(_utc_now()),
                        }
                    ).eq("id", recipient_id).execute()
                    await record_in_app_notification(
                        user_id,
                        "admin_broadcast",
                        {
                            "title": payload["title"],
                            "body": payload["body"],
                            "url": payload["url"],
                            "campaign_id": campaign_id,
                        },
                        supabase,
                    )
                elif delivery.failed > 0:
                    # Subscriptions existed but every live one was rejected by
                    # the push service: a real delivery failure, with reasons.
                    failed_count += 1
                    supabase.table("admin_notification_recipients").update(
                        {
                            "status": "failed",
                            "error": (
                                "all devices failed: "
                                + ",".join(sorted(set(delivery.errors)))
                            )[:500],
                        }
                    ).eq("id", recipient_id).execute()
                else:
                    skipped_count += 1
                    supabase.table("admin_notification_recipients").update(
                        {
                            "status": "skipped",
                            "skip_reason": (
                                "subscriptions_expired"
                                if delivery.stale_removed > 0
                                else "no_active_subscriptions"
                            ),
                        }
                    ).eq("id", recipient_id).execute()
            except Exception as exc:
                failed_count += 1
                supabase.table("admin_notification_recipients").update(
                    {
                        "status": "failed",
                        "error": str(exc)[:500],
                    }
                ).eq("id", recipient_id).execute()
                logger.warning(
                    "admin notification delivery failed campaign=%s user=%s",
                    campaign_id,
                    user_id,
                    exc_info=True,
                )
        if not made_progress:
            break

    finished = _utc_now()
    supabase.table("admin_notification_campaigns").update(
        {
            "status": "completed",
            "completed_at": _iso(finished),
            "recipients_sent": sent_count,
            "recipients_skipped": skipped_count,
            "recipients_failed": failed_count,
        }
    ).eq("id", campaign_id).execute()
    return {"sent": sent_count, "skipped": skipped_count, "failed": failed_count}


async def create_admin_notification_campaign(
    body: AdminNotificationCreate,
    supabase: Client,
    *,
    settings: Settings,
    created_by: str | None = None,
) -> AdminNotificationCreateResponse:
    now = _utc_now()
    send_now = _should_send_immediately(body.scheduled_at, now)
    initial_status = "pending" if send_now else "scheduled"

    tier_value = body.target_tier.value if body.target_tier else None
    segment_value = (body.segment_value or "").strip() or None
    target_skills = [s.strip() for s in (body.target_skills or []) if s and s.strip()] or None
    campaign_row = {
        "title": body.title.strip(),
        "body": body.body.strip(),
        "url": body.url.strip() if body.url else None,
        "target_audience": body.target_audience.value,
        "target_tier": tier_value,
        "segment_value": segment_value,
        "target_skills": target_skills,
        "is_sponsored": bool(body.is_sponsored),
        "advertiser_name": (body.advertiser_name or "").strip() or None,
        "advertiser_logo_url": (body.advertiser_logo_url or "").strip() or None,
        "click_url": (body.click_url or "").strip() or None,
        "scheduled_at": _iso(body.scheduled_at),
        "status": initial_status,
        "created_by": created_by,
    }
    insert_res = (
        supabase.table("admin_notification_campaigns")
        .insert(campaign_row)
        .execute()
    )
    inserted = insert_res.data
    if isinstance(inserted, list):
        campaign = inserted[0] if inserted else {}
    elif isinstance(inserted, dict):
        campaign = inserted
    else:
        campaign = {}
    campaign_id = str(campaign.get("id") or "")

    user_ids = _fetch_target_user_ids(
        supabase,
        target_audience=body.target_audience,
        target_tier=tier_value,
        segment_value=segment_value,
        target_skills=target_skills,
    )
    _insert_recipient_rows(supabase, campaign_id, user_ids)

    supabase.table("admin_notification_campaigns").update(
        {"recipients_queued": len(user_ids)}
    ).eq("id", campaign_id).execute()

    response_status: str
    message: str
    if send_now:
        if not vapid_configured(settings):
            supabase.table("admin_notification_campaigns").update(
                {"status": "failed", "completed_at": _iso(_utc_now())}
            ).eq("id", campaign_id).execute()
            response_status = "completed"
            message = (
                f"Queued {len(user_ids)} recipient(s); VAPID not configured — "
                "delivery skipped"
            )
        else:
            # Delivery runs in the background (route schedules deliver_campaign)
            # so large audiences don't time out the compose request.
            response_status = "sending"
            message = (
                f"Queued {len(user_ids)} recipient(s) — delivery running in "
                "background"
            )
    else:
        response_status = "scheduled"
        message = f"Scheduled for {body.scheduled_at.isoformat() if body.scheduled_at else 'later'}"

    return AdminNotificationCreateResponse(
        campaign_id=campaign_id,
        status=response_status,  # type: ignore[arg-type]
        target_audience=body.target_audience,
        target_tier=body.target_tier,
        segment_value=segment_value,
        recipients_queued=len(user_ids),
        scheduled_at=body.scheduled_at,
        message=message,
    )


async def dispatch_due_campaigns(
    supabase: Client,
    *,
    settings: Settings,
) -> AdminNotificationDispatchResponse:
    """Cron helper: send campaigns whose scheduled_at is due."""
    now_iso = _iso(_utc_now())
    due_res = (
        supabase.table("admin_notification_campaigns")
        .select("id")
        .in_("status", ["pending", "scheduled"])
        .lte("scheduled_at", now_iso)
        .execute()
    )
    campaigns = [str(r["id"]) for r in (due_res.data or []) if isinstance(r, dict) and r.get("id")]

    total_sent = 0
    total_skipped = 0
    total_failed = 0
    for campaign_id in campaigns:
        counts = await deliver_campaign(campaign_id, supabase, settings=settings)
        total_sent += counts["sent"]
        total_skipped += counts["skipped"]
        total_failed += counts["failed"]

    return AdminNotificationDispatchResponse(
        campaigns_processed=len(campaigns),
        recipients_sent=total_sent,
        recipients_skipped=total_skipped,
        recipients_failed=total_failed,
    )


_CAMPAIGN_SUMMARY_FIELDS = (
    "id, title, status, target_audience, target_tier, segment_value, created_at, "
    "scheduled_at, started_at, completed_at, recipients_queued, recipients_sent, "
    "recipients_skipped, recipients_failed, is_sponsored, advertiser_name, clicks"
)


def list_campaigns(supabase: Client, *, limit: int = 20) -> list[dict[str, Any]]:
    """Recent campaigns with delivery counters, newest first."""
    result = (
        supabase.table("admin_notification_campaigns")
        .select(_CAMPAIGN_SUMMARY_FIELDS)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return [r for r in (result.data or []) if isinstance(r, dict)]
