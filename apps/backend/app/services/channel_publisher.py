"""Publish jobs and hooks to WhatsApp Channel (+ optional Facebook webhook)."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.whatsapp_channel import send_whatsapp_channel_message

logger = logging.getLogger(__name__)

METRIC = "channel_publish"


def _job_url(job_id: str) -> str:
    base = get_settings().app_url.rstrip("/")
    return f"{base}/jobs/{job_id}"


def _format_kwacha(ngwee: int | None) -> str:
    if not ngwee:
        return ""
    return f"K{ngwee // 100:,}"


def format_new_job_channel_post(job: dict[str, Any]) -> str:
    """Platform-specific copy for WhatsApp Channel new-job posts."""
    title = job.get("title") or "New role"
    company = job.get("company") or "Employer"
    location = job.get("location") or "Zambia"
    job_id = str(job.get("id") or "")
    closing = job.get("closing_date") or "See listing"
    emp = job.get("employment_type") or ""
    category = emp.replace("_", " ").title() if emp else "Job"
    salary_bits: list[str] = []
    if job.get("salary_min_ngwee"):
        salary_bits.append(_format_kwacha(int(job["salary_min_ngwee"])))
    if job.get("salary_max_ngwee"):
        salary_bits.append(_format_kwacha(int(job["salary_max_ngwee"])))
    salary = " – ".join(salary_bits) if salary_bits else ""

    lines = [
        f"🆕 *{title}*",
        f"🏢 {company}",
        f"📍 {location}",
        f"🏷️ {category}",
    ]
    if salary:
        lines.append(f"💰 {salary}")
    lines.extend(
        [
            f"⏰ Apply by: {closing}",
            "",
            f"👉 Apply now: {_job_url(job_id)}",
            "",
            "_ZedApply — AI-matched jobs for Zambia_",
        ]
    )
    return "\n".join(lines)


async def _log_publish(
    supabase: Client,
    *,
    job_id: str | None,
    channel: str,
    publish_kind: str,
    success: bool,
    text: str,
    error: str | None = None,
) -> None:
    row = {
        "job_id": job_id,
        "channel": channel,
        "publish_kind": publish_kind,
        "success": success,
        "error_message": error,
        "payload_preview": text[:500],
        "published_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        if job_id:
            supabase.table("channel_publish_log").upsert(
                row,
                on_conflict="job_id,channel,publish_kind",
            ).execute()
        else:
            supabase.table("channel_publish_log").insert(row).execute()
    except Exception:
        logger.warning("channel_publish_log write failed", exc_info=True)


async def _post_facebook_webhook(text: str) -> bool:
    url = (get_settings().facebook_group_webhook_url or "").strip()
    if not url:
        return False
    try:
        async with httpx.AsyncClient() as client:
            r = await client.post(url, json={"text": text}, timeout=10.0)
            return r.status_code < 400
    except Exception:
        logger.warning("facebook_group_webhook failed", exc_info=True)
        return False


async def publish_text_to_channels(
    supabase: Client,
    text: str,
    *,
    job_id: str | None = None,
    publish_kind: str = "new_job",
) -> dict[str, bool]:
    """Publish to WA Channel + optional Facebook webhook; log + metrics."""
    settings = get_settings()
    results: dict[str, bool] = {"whatsapp_channel": False, "facebook_group": False}

    if settings.whatsapp_channel_publish_enabled and settings.whatsapp_publish_channel_id:
        try:
            await send_whatsapp_channel_message(settings.whatsapp_publish_channel_id, text)
            results["whatsapp_channel"] = True
            await _log_publish(
                supabase,
                job_id=job_id,
                channel="whatsapp_channel",
                publish_kind=publish_kind,
                success=True,
                text=text,
            )
        except Exception as exc:
            await _log_publish(
                supabase,
                job_id=job_id,
                channel="whatsapp_channel",
                publish_kind=publish_kind,
                success=False,
                text=text,
                error=str(exc)[:200],
            )
            record_automation_failure(supabase, METRIC, str(exc))

    if settings.facebook_group_webhook_url:
        fb_ok = await _post_facebook_webhook(text)
        results["facebook_group"] = fb_ok
        await _log_publish(
            supabase,
            job_id=job_id,
            channel="facebook_group",
            publish_kind=publish_kind,
            success=fb_ok,
            text=text,
            error=None if fb_ok else "webhook_failed",
        )

    if any(results.values()):
        record_automation_success(supabase, METRIC)
    return results


async def publish_job_to_channels(
    supabase: Client,
    job_id: str,
    *,
    publish_kind: str = "new_job",
) -> dict[str, bool]:
    """Load job row and publish if active + public."""
    settings = get_settings()
    if not settings.whatsapp_channel_publish_enabled and not settings.facebook_group_webhook_url:
        return {}

    res = (
        supabase.table("jobs")
        .select(
            "id, title, company, location, closing_date, employment_type, "
            "salary_min_ngwee, salary_max_ngwee, is_active, is_review_required"
        )
        .eq("id", job_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        return {}
    job = res.data[0]
    if not job.get("is_active") or job.get("is_review_required"):
        return {}

    text = format_new_job_channel_post(job)
    return await publish_text_to_channels(
        supabase, text, job_id=job_id, publish_kind=publish_kind
    )


async def publish_deadline_reminders(supabase: Client) -> dict[str, int]:
    """Post deadline alerts for jobs closing in 7/3/1/0 days."""
    today = date.today()
    offsets = {7: "deadline_alert", 3: "deadline_alert", 1: "deadline_alert", 0: "deadline_alert"}
    sent = skipped = 0
    for days, kind in offsets.items():
        target = (today + timedelta(days=days)).isoformat()
        rows = (
            supabase.table("jobs")
            .select("id, title, company, closing_date")
            .eq("is_active", True)
            .eq("closing_date", target)
            .limit(20)
            .execute()
        )
        for job in rows.data or []:
            jid = str(job["id"])
            label = "today" if days == 0 else f"in {days} day(s)"
            text = (
                f"⏰ *Deadline {label}*\n"
                f"{job.get('title')} at {job.get('company')}\n"
                f"👉 {_job_url(jid)}"
            )
            res = await publish_text_to_channels(supabase, text, job_id=jid, publish_kind=kind)
            if any(res.values()):
                sent += 1
            else:
                skipped += 1
    return {"sent": sent, "skipped": skipped}
