"""Publish jobs and hooks to WhatsApp Channel (+ optional Facebook webhook)."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success
from app.services.channel_pacing import social_gate_ok
from app.services.job_social_card import format_kwacha, get_or_render_job_card
from app.services.social_graph_publisher import (
    facebook_enabled,
    get_last_graph_error,
    instagram_enabled,
    publish_to_facebook_page,
    publish_to_instagram,
)
from app.services.whatsapp_channel import send_whatsapp_channel_message

logger = logging.getLogger(__name__)

METRIC = "channel_publish"


def _job_url(job_id: str) -> str:
    base = get_settings().app_url.rstrip("/")
    return f"{base}/jobs/{job_id}"


def _wants_card_image() -> bool:
    """True when any enabled channel consumes the branded card image."""
    settings = get_settings()
    wa_image = (
        settings.whatsapp_channel_publish_enabled
        and settings.whatsapp_publish_channel_id
        and settings.whatsapp_channel_image_enabled
    )
    return bool(wa_image) or facebook_enabled() or instagram_enabled()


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
    if job.get("salary_min"):
        salary_bits.append(format_kwacha(int(job["salary_min"])))
    if job.get("salary_max"):
        salary_bits.append(format_kwacha(int(job["salary_max"])))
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
    image_url: str | None = None,
) -> dict[str, bool]:
    """Publish to WA Channel + optional Facebook Page/Group + Instagram.

    ``image_url`` (a public social-cards URL) is sent as the WhatsApp channel
    image (caption = text) when whatsapp_channel_image_enabled, attached to the
    Facebook Page post, and is required for Instagram.
    """
    settings = get_settings()
    results: dict[str, bool] = {"whatsapp_channel": False, "facebook_group": False}

    if settings.whatsapp_channel_publish_enabled and settings.whatsapp_publish_channel_id:
        try:
            wa_image = image_url if settings.whatsapp_channel_image_enabled else None
            wa_res = await send_whatsapp_channel_message(
                settings.whatsapp_publish_channel_id, text, image_url=wa_image
            )
            if isinstance(wa_res, dict) and wa_res.get("status") == "skipped":
                # Daily channel-post cap hit — deliberately not published, not an error.
                logger.info("whatsapp channel post skipped by pacing: %s", wa_res.get("reason"))
            else:
                # Delivered now or scheduled to a paced future slot — both count
                # as published (the dispatcher sends deferred posts when due).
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

    # Facebook/Instagram have no send queue, so pace them with a skip-gate: at
    # most one social post per gap window / daily cap. Evaluate once so FB and IG
    # post together (or skip together) rather than splitting a burst.
    social_ok = None
    if facebook_enabled() or (instagram_enabled() and image_url):
        social_ok = social_gate_ok(
            supabase,
            gap_minutes=settings.channel_post_min_gap_minutes,
            daily_cap=settings.channel_post_daily_cap,
            window_start_hour=settings.channel_post_window_start_hour,
            window_end_hour=settings.channel_post_window_end_hour,
            tz_offset_hours=settings.channel_post_tz_offset_hours,
        )

    if facebook_enabled():
        if not social_ok:
            logger.info("facebook page post skipped by pacing")
        else:
            page_ok = await publish_to_facebook_page(text, image_url)
            results["facebook_page"] = page_ok
            await _log_publish(
                supabase,
                job_id=job_id,
                channel="facebook_page",
                publish_kind=publish_kind,
                success=page_ok,
                text=text,
                error=None if page_ok else (get_last_graph_error("facebook_page") or "graph_failed"),
            )

    if instagram_enabled() and image_url:
        if not social_ok:
            logger.info("instagram post skipped by pacing")
        else:
            ig_ok = await publish_to_instagram(image_url, text)
            results["instagram"] = ig_ok
            await _log_publish(
                supabase,
                job_id=job_id,
                channel="instagram",
                publish_kind=publish_kind,
                success=ig_ok,
                text=text,
                error=None if ig_ok else (get_last_graph_error("instagram") or "graph_failed"),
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
    if not (
        settings.whatsapp_channel_publish_enabled
        or settings.facebook_group_webhook_url
        or facebook_enabled()
        or instagram_enabled()
    ):
        return {}

    res = (
        supabase.table("jobs")
        .select(
            "id, title, company, location, closing_date, employment_type, "
            "salary_min, salary_max, is_active, is_review_required, description, "
            "social_card_url, requires_zaqa"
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
    if len((job.get("description") or "").strip()) < 80:
        # The job page the post links to would be effectively empty.
        return {}

    # Only render a branded card when a card-consuming channel (WA image /
    # FB / IG) is on — skip the render+upload otherwise. The helper reuses
    # jobs.social_card_url when set and persists fresh renders back to the
    # row (best-effort) so /jobs/{id} serves the same card as its og:image.
    image_url = None
    if _wants_card_image():
        image_url = await get_or_render_job_card(supabase, job)

    text = format_new_job_channel_post(job)
    return await publish_text_to_channels(
        supabase, text, job_id=job_id, publish_kind=publish_kind, image_url=image_url
    )


def _deadline_offsets() -> list[int]:
    raw = get_settings().deadline_reminder_days or "4,2,1"
    days: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            days.append(int(part))
        except ValueError:
            continue
    return days or [4, 2, 1]


async def _already_published(
    supabase: Client, job_id: str, publish_kind: str
) -> bool:
    """True if this (job, kind) was already published successfully.

    Deadline reminders are driven by an every-5-minute cron; without this the
    same job would be re-posted to the channel every 5 minutes on its
    reminder day. A given (job, offset) only ever matches on one calendar day,
    so a single successful row means "already sent".
    """
    try:
        res = (
            supabase.table("channel_publish_log")
            .select("id")
            .eq("job_id", job_id)
            .eq("publish_kind", publish_kind)
            .eq("success", True)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception:
        logger.warning("deadline dedup check failed job=%s", job_id, exc_info=True)
        return False


async def publish_deadline_reminders(supabase: Client) -> dict[str, int]:
    """Post one deadline alert per job on each configured days-before offset.

    Deduped per (job, offset) so the every-5-minute cron cannot re-spam.
    """
    today = date.today()
    sent = skipped = 0
    for days in _deadline_offsets():
        kind = f"deadline_{days}d"
        target = (today + timedelta(days=days)).isoformat()
        rows = (
            supabase.table("jobs")
            .select(
                "id, title, company, closing_date, description, "
                "salary_min, salary_max, location, social_card_url, requires_zaqa"
            )
            .eq("is_active", True)
            .eq("is_review_required", False)
            .eq("closing_date", target)
            .limit(50)
            .execute()
        )
        for job in rows.data or []:
            jid = str(job["id"])
            # Never advertise a job we can't stand behind: review-gated rows are
            # excluded above, and a near-empty description means the job page
            # the post links to has nothing to show.
            if len((job.get("description") or "").strip()) < 80:
                skipped += 1
                continue
            if await _already_published(supabase, jid, kind):
                skipped += 1
                continue
            # Warm jobs.social_card_url before the link goes out. A deadline
            # reminder can be a job's FIRST channel post (e.g. it never got a
            # "new job" announcement), so without this its /jobs/{id} og:image
            # falls to the dynamic /api/og?jobId= route — a live render that
            # round-trips to the backend for job data. That extra latency made
            # WhatsApp's link-preview crawler show no image at all for some
            # posts even after the og:image endpoint itself was fixed. The
            # static card is a no-op re-render once already set.
            try:
                await get_or_render_job_card(supabase, job)
            except Exception:
                logger.warning("card warm-up failed job=%s", jid, exc_info=True)
            label = "today" if days == 0 else f"in {days} day{'s' if days != 1 else ''}"
            text = (
                f"⏰ *Closing {label}*\n"
                f"{job.get('title')} at {job.get('company')}\n"
                f"👉 {_job_url(jid)}"
            )
            image_url = None
            if _wants_card_image():
                try:
                    from app.services.social_cards import render_countdown_card

                    card = await render_countdown_card(
                        {
                            "days": str(days),
                            "title": str(job.get("title") or ""),
                            "company": str(job.get("company") or ""),
                            "closing_date": str(job.get("closing_date") or ""),
                        },
                        supabase,
                        slug=jid,
                    )
                    image_url = card.get("design_url")
                except Exception:
                    logger.warning("countdown render failed job=%s", jid, exc_info=True)
            res = await publish_text_to_channels(
                supabase, text, job_id=jid, publish_kind=kind, image_url=image_url
            )
            if any(res.values()):
                sent += 1
            else:
                skipped += 1
    return {"sent": sent, "skipped": skipped}
