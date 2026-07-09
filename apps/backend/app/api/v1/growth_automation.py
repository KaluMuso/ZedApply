"""Growth automation cron endpoints (n8n)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.deps import get_supabase
from app.api.v1.admin_ingest import _require_cron_auth
from app.services.channel_polls import PollValidationError, schedule_polls, send_due_polls
from app.services.behavioral_content import build_behavioral_payload, run_behavioral_content_engine
from app.services.channel_publisher import publish_deadline_reminders, publish_job_to_channels
from app.services.content_channel_publisher import repost_unpublished_content_to_channel
from app.services.content_factory import run_content_factory
from app.services.retention_engine import run_retention_nudges
from app.services.salary_spotlight import publish_salary_spotlight
from app.services.weekly_growth_loop import run_weekly_whatsapp_growth_loop
from app.services.weekly_roundup import run_weekly_roundup
from app.services.referral_broadcast import run_weekly_referral_broadcast

logger = logging.getLogger(__name__)

# GET /insights lives in admin_growth.py (identical fetch_growth_insights
# call) — this router deliberately does not redeclare it to avoid a path
# collision now that both routers are mounted under /admin/growth.
router = APIRouter(prefix="/admin/growth", tags=["Admin Growth"])


@router.get("/behavioral-v2")
async def behavioral_v2_preview(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await build_behavioral_payload(supabase)


@router.post("/behavioral-publish")
async def behavioral_publish(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_behavioral_content_engine(supabase)


@router.post("/channel-publish-job/{job_id}")
async def channel_publish_job(
    job_id: str,
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await publish_job_to_channels(supabase, job_id)


@router.post("/deadline-reminders")
async def deadline_reminders(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    reminders = await publish_deadline_reminders(supabase)
    # Piggyback the once-per-day salary spotlight on the same cron tick.
    # Its failure must never fail the deadline reminders response.
    try:
        spotlight = await publish_salary_spotlight(supabase)
    except Exception:
        logger.warning("salary spotlight run failed", exc_info=True)
        spotlight = {"sent": 0, "skipped": 0, "reason": "error"}
    # Also drain any due engagement polls on the same tick, so scheduled polls
    # fire without needing a separate n8n cron. Best-effort.
    try:
        polls = await send_due_polls(supabase)
    except Exception:
        logger.warning("due-polls send failed", exc_info=True)
        polls = {"sent": 0, "failed": 0, "reason": "error"}
    return {**reminders, "salary_spotlight": spotlight, "polls": polls}


@router.post("/weekly-growth-loop")
async def weekly_growth_loop(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_weekly_whatsapp_growth_loop(supabase)


@router.post("/weekly-roundup")
async def weekly_roundup(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_weekly_roundup(supabase)


@router.post("/weekly-referral-broadcast")
async def weekly_referral_broadcast(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_weekly_referral_broadcast(supabase)


@router.post("/retention-nudges")
async def retention_nudges(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await run_retention_nudges(supabase)


@router.post("/content-factory")
async def content_factory(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    result = await run_content_factory(supabase)
    repost = await repost_unpublished_content_to_channel(supabase)
    return {**result, "channel_repost": repost}


@router.post("/content-repost-channel")
async def content_repost_channel(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await repost_unpublished_content_to_channel(supabase)


@router.get("/metrics")
async def automation_metrics_snapshot(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    res = supabase.table("automation_metrics").select("*").execute()
    return {"metrics": res.data or []}


class PollItem(BaseModel):
    question: str
    options: list[str]
    multiple_answers: bool = False


class PollScheduleRequest(BaseModel):
    polls: list[PollItem] = Field(..., min_length=1)
    # Spread the batch across this many days at fuzzed in-window times.
    over_days: int = Field(5, ge=1, le=60)


@router.post("/polls/schedule")
async def polls_schedule(
    body: PollScheduleRequest,
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Queue a batch of engagement polls, fuzzed across `over_days` days."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    try:
        rows = schedule_polls(
            supabase, [p.model_dump() for p in body.polls], over_days=body.over_days
        )
    except PollValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"scheduled": len(rows), "polls": rows}


@router.post("/polls/tick")
async def polls_tick(
    admin_api_key: str | None = Header(None, alias="ADMIN_API_KEY"),
    x_admin_api_key: str | None = Header(None, alias="X-ADMIN-API-KEY"),
    ingest_api_key: str | None = Header(None, alias="INGEST_API_KEY"),
    x_ingest_api_key: str | None = Header(None, alias="X-INGEST-API-KEY"),
    supabase=Depends(get_supabase),
    settings: Settings = Depends(get_settings),
):
    """Send any polls whose fuzzed schedule time has arrived (n8n cron tick)."""
    _require_cron_auth(
        settings, admin_api_key, x_admin_api_key, ingest_api_key, x_ingest_api_key
    )
    return await send_due_polls(supabase)
