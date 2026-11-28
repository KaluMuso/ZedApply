"""Admin cron endpoints authenticated via admin / ingest API key (n8n)."""
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status

from app.core.admin_auth import require_cron_api_key
from app.core.config import Settings, get_settings
from app.core.deps import get_supabase
from app.schemas.admin import (
    DailyDigestBatchResponse,
    DailyDigestMessage,
    DailyDigestSendResponse,
    RenewalReminderSendResponse,
)
from app.schemas.matching import BatchMatchAcceptedResponse
from app.services.admin_alerts import check_review_queue_and_alert
from app.services.batch_matching import create_batch_run, run_nightly_batch_match
from app.services.daily_digest import (
    build_daily_digest_batch,
    run_email_daily_digest,
    run_email_weekly_digest,
    run_whatsapp_daily_digest,
    run_whatsapp_weekly_digest,
)
from app.services.growth_insights import fetch_growth_insights
from app.services.email_delivery import check_resend_health
from app.services.renewal_reminders import run_renewal_reminder_emails
from app.services.resend_alerts import queue_resend_ops_whatsapp_alert, report_resend_failure

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin Cron"])


def _require_cron_auth(
    settings: Settings,
    admin_api_key: str | None,
    x_admin_api_key: str | None,
    ingest_api_key: str | None,
    x_ingest_api_key: str | None,
) -> None:
    require_cron_api_key(
        settings,
        admin_api_key=admin_api_key,
        x_admin_api_key=x_admin_api_key,
        ingest_api_key=ingest_api_key,
        x_ingest_api_key=x_ingest_api_key,
    )


@router.post("/check-review-queue")
async def check_review_queue(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Hourly cron: alert admin when review backlog crosses 10/25/50/100 jobs."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await check_review_queue_and_alert(supabase, settings)


@router.post("/resend/health-probe")
async def resend_health_probe(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Hourly cron: probe Resend API (Domains.list) via RESEND_API_KEY — alert on 403."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    report = check_resend_health(
        resend_api_key=settings.resend_api_key,
        resend_from_email=settings.resend_from_email,
    )
    payload = report.as_dict()
    if report.status != "ok":
        report_resend_failure(
            report.message,
            context={"code": report.code, "probe": "hourly_health_probe"},
            level="error",
        )
        await queue_resend_ops_whatsapp_alert(
            supabase,
            settings,
            summary=report.message,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=payload,
        )
    return payload


@router.post("/trigger-daily-digest-email", response_model=DailyDigestSendResponse)
async def trigger_daily_digest_email(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """07:00 cron: send daily match digests via Resend (default channel)."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    stats = await run_email_daily_digest(supabase)
    return DailyDigestSendResponse(**stats)


@router.post("/trigger-daily-digest-whatsapp", response_model=DailyDigestSendResponse)
async def trigger_daily_digest_whatsapp(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """07:00 cron: send WhatsApp digests for Starter+ users on whatsapp/both."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    stats = await run_whatsapp_daily_digest(supabase)
    return DailyDigestSendResponse(**stats)


@router.post("/trigger-weekly-digest-email", response_model=DailyDigestSendResponse)
async def trigger_weekly_digest_email(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Monday 08:00 CAT cron: weekly email roundup for alert_frequency=weekly."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    stats = await run_email_weekly_digest(supabase)
    return DailyDigestSendResponse(**stats)


@router.post("/trigger-weekly-digest-whatsapp", response_model=DailyDigestSendResponse)
async def trigger_weekly_digest_whatsapp(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Monday 08:00 CAT cron: weekly WhatsApp roundup for Starter+ weekly users."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    stats = await run_whatsapp_weekly_digest(supabase)
    return DailyDigestSendResponse(**stats)


@router.get("/trigger-daily-digest", response_model=DailyDigestBatchResponse)
async def trigger_daily_digest(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Legacy: build WhatsApp payloads without sending. Prefer trigger-daily-digest-whatsapp."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    rows = await build_daily_digest_batch(supabase)
    return DailyDigestBatchResponse(
        messages=[DailyDigestMessage(**row) for row in rows],
    )


async def _run_batch_match_task(
    batch_id: str, supabase, settings: Settings
) -> None:
    try:
        await run_nightly_batch_match(supabase, batch_id, settings=settings)
    except Exception:
        logger.exception("nightly batch-match task failed batch_id=%s", batch_id)


@router.post(
    "/batch-match",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=BatchMatchAcceptedResponse,
)
async def batch_match(
    background_tasks: BackgroundTasks,
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Nightly cron: precompute matches for all active users (n8n 02:00 CAT)."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    batch_id = await create_batch_run(supabase)
    background_tasks.add_task(_run_batch_match_task, batch_id, supabase, settings)
    return BatchMatchAcceptedResponse(
        batch_run_id=batch_id,
        message="Batch matching started",
    )


@router.post(
    "/trigger-renewal-reminders",
    response_model=RenewalReminderSendResponse,
    operation_id="admin_trigger_renewal_reminders",
)
async def trigger_renewal_reminders(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Daily cron: email paid users N days before billing period ends (default 3)."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    stats = await run_renewal_reminder_emails(supabase)
    return RenewalReminderSendResponse(**stats)


@router.get("/growth-insights")
async def get_growth_insights(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Behavioral stats for n8n social content (applications, trending jobs, deadlines)."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await fetch_growth_insights(supabase)
