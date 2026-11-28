"""Bulk-approve review-queue jobs that now pass the publish quality checks."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.core.deps import get_supabase, require_admin
from app.services.review_queue_approve import approve_jobs, evaluate_pending_jobs

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(require_admin)],
)


class ReviewQueueBulkApproveRequest(BaseModel):
    # Defaults to a dry run: approving publishes jobs, so writes are opt-in.
    dry_run: bool = True
    limit: int = Field(200, ge=1, le=1000)


class ReviewQueueBulkApproveResponse(BaseModel):
    dry_run: bool
    scanned: int
    eligible: int
    approved: int
    still_failing: dict[str, int]
    sample_job_ids: list[str]


@router.post(
    "/review-jobs/bulk-approve-passing",
    response_model=ReviewQueueBulkApproveResponse,
)
async def bulk_approve_passing(
    body: ReviewQueueBulkApproveRequest,
    current_user: dict = Depends(require_admin),
    supabase=Depends(get_supabase),
):
    """Approve pending review jobs that now fully pass compute_review_state.

    Requires apply path + future closing date + description/skills quality +
    existing embedding; skips junk-marked and expired rows. Does not post to
    channels. Idempotent; ``dry_run`` defaults to true.
    """
    scanned, eligible, skipped = await run_in_threadpool(
        evaluate_pending_jobs, supabase, body.limit
    )
    approved = 0
    if not body.dry_run and eligible:
        approved = await run_in_threadpool(
            approve_jobs, supabase, eligible, str(current_user["id"])
        )
    logger.info(
        "review_queue_bulk_approve admin=%s dry_run=%s scanned=%s eligible=%s approved=%s",
        current_user["id"], body.dry_run, scanned, len(eligible), approved,
    )
    return ReviewQueueBulkApproveResponse(
        dry_run=body.dry_run,
        scanned=scanned,
        eligible=len(eligible),
        approved=approved,
        still_failing=dict(skipped),
        sample_job_ids=eligible[:20],
    )
