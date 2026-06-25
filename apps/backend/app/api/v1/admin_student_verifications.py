"""Admin endpoints for the student verification review queue (PR U1).

Routes:
  GET    /admin/student-verifications                ΓÇö paginated review queue
  POST   /admin/student-verifications/{id}/approve   ΓÇö approve attempt
  POST   /admin/student-verifications/{id}/reject    ΓÇö reject attempt with reason

Mirrors the pattern of apps/backend/app/api/v1/admin_review_jobs.py.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from supabase import Client

from app.core.deps import get_supabase, require_admin
from app.schemas.student_verification import (
    StudentVerificationAdminQueueItem,
    StudentVerificationAdminQueueResponse,
    StudentVerificationApproveRequest,
    StudentVerificationRejectRequest,
    StudentVerificationRecord,
    StudentVerificationStatus,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/student-verifications", tags=["Admin Student Verifications"])

_STUDENT_ID_BUCKET = "student-ids"

# Admins click rows on their own schedule ΓÇö give a longer TTL than user
# self-view (1h) but still bounded.
_ADMIN_SIGNED_URL_TTL_SECONDS = 60 * 60 * 4  # 4 hours


async def _signed_url(supabase: Client, path: str | None, ttl: int) -> str | None:
    if not path:
        return None
    try:
        result = supabase.storage.from_(_STUDENT_ID_BUCKET).create_signed_url(path, ttl)
        if isinstance(result, dict):
            return result.get("signedURL") or result.get("signed_url")
        return None
    except Exception:
        logger.warning("admin signed URL generation failed for %s", path, exc_info=True)
        return None


@router.get("", response_model=StudentVerificationAdminQueueResponse)
async def list_queue(
    status_filter: StudentVerificationStatus | None = Query(
        "pending",
        alias="status",
        description="Filter by status. Default is 'pending' (the active queue).",
    ),
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    _admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> StudentVerificationAdminQueueResponse:
    """Paginated review queue. Joins user identity columns for display."""
    query = (
        supabase.table("student_verifications")
        .select(
            "id, user_id, institution_name, university_id, course_of_study, "
            "expected_graduation_year, status, photo_storage_path, "
            "created_at, users(email, full_name, phone)",
            count="estimated",
        )
        .order("created_at", desc=False)  # FIFO so old submissions don't rot
        .range(offset, offset + limit - 1)
    )
    if status_filter:
        query = query.eq("status", status_filter)

    try:
        res = query.execute()
    except Exception as exc:
        logger.exception("admin student_verifications list failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not load review queue.",
        ) from exc

    rows = res.data or []
    items: list[StudentVerificationAdminQueueItem] = []
    for r in rows:
        user_embed = r.get("users") or {}
        signed = await _signed_url(
            supabase, r.get("photo_storage_path"), _ADMIN_SIGNED_URL_TTL_SECONDS
        )
        items.append(
            StudentVerificationAdminQueueItem(
                id=r["id"],
                user_id=r["user_id"],
                user_email=user_embed.get("email"),
                user_full_name=user_embed.get("full_name"),
                user_phone=user_embed.get("phone"),
                institution_name=r.get("institution_name"),
                university_id=r.get("university_id"),
                course_of_study=r.get("course_of_study"),
                expected_graduation_year=r.get("expected_graduation_year"),
                status=r["status"],
                photo_signed_url=signed,
                created_at=r["created_at"],
            )
        )

    total: int | None = None
    if hasattr(res, "count") and isinstance(res.count, int):
        total = res.count
    next_offset = offset + limit if len(rows) == limit else None
    return StudentVerificationAdminQueueResponse(
        items=items, next_offset=next_offset, total=total
    )


async def _resolve_attempt(supabase: Client, verification_id: str) -> dict:
    res = (
        supabase.table("student_verifications")
        .select("*")
        .eq("id", verification_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found.")
    return res.data[0]


@router.post("/{verification_id}/approve", response_model=StudentVerificationRecord)
async def approve_attempt(
    verification_id: str,
    body: StudentVerificationApproveRequest | None = None,
    admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> StudentVerificationRecord:
    """Approve a verification attempt. Idempotent ΓÇö re-approving is a no-op."""
    attempt = await _resolve_attempt(supabase, verification_id)
    if attempt["status"] == "approved":
        # Idempotent ΓÇö return the existing row with a fresh signed URL.
        signed = await _signed_url(
            supabase, attempt.get("photo_storage_path"), _ADMIN_SIGNED_URL_TTL_SECONDS
        )
        attempt["photo_signed_url"] = signed
        return StudentVerificationRecord(**attempt)

    now = datetime.now(timezone.utc).isoformat()
    patch: dict = {
        "status": "approved",
        "reviewed_by_user_id": admin.get("id"),
        "reviewed_at": now,
        "rejection_reason": None,
    }
    if body is not None:
        if body.institution_name:
            patch["institution_name"] = body.institution_name
        if body.reviewer_notes:
            patch["reviewer_notes"] = body.reviewer_notes

    try:
        upd = (
            supabase.table("student_verifications")
            .update(patch)
            .eq("id", verification_id)
            .execute()
        )
    except Exception as exc:
        logger.exception("approve update failed id=%s", verification_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not approve.",
        ) from exc
    if not upd.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Approve update returned empty.",
        )

    # Flip user-level flags. We DO NOT clear flags on other historic
    # rejected attempts ΓÇö they're audit trail.
    try:
        supabase.table("users").update({
            "is_student": True,
            "student_verification_status": "approved",
        }).eq("id", attempt["user_id"]).execute()
    except Exception:
        logger.warning("users flag flip on approve failed", exc_info=True)

    row = upd.data[0]
    row["photo_signed_url"] = await _signed_url(
        supabase, row.get("photo_storage_path"), _ADMIN_SIGNED_URL_TTL_SECONDS
    )
    return StudentVerificationRecord(**row)


@router.post("/{verification_id}/reject", response_model=StudentVerificationRecord)
async def reject_attempt(
    verification_id: str,
    body: StudentVerificationRejectRequest,
    admin: dict = Depends(require_admin),
    supabase: Client = Depends(get_supabase),
) -> StudentVerificationRecord:
    """Reject a verification attempt with a reason shown to the user."""
    attempt = await _resolve_attempt(supabase, verification_id)
    if attempt["status"] == "rejected":
        # Idempotent ΓÇö return row.
        signed = await _signed_url(
            supabase, attempt.get("photo_storage_path"), _ADMIN_SIGNED_URL_TTL_SECONDS
        )
        attempt["photo_signed_url"] = signed
        return StudentVerificationRecord(**attempt)

    now = datetime.now(timezone.utc).isoformat()
    patch: dict = {
        "status": "rejected",
        "rejection_reason": body.rejection_reason,
        "reviewer_notes": body.reviewer_notes,
        "reviewed_by_user_id": admin.get("id"),
        "reviewed_at": now,
    }
    try:
        upd = (
            supabase.table("student_verifications")
            .update(patch)
            .eq("id", verification_id)
            .execute()
        )
    except Exception as exc:
        logger.exception("reject update failed id=%s", verification_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not reject.",
        ) from exc
    if not upd.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Reject update returned empty.",
        )

    # Re-derive user-level state. If there's any approved attempt, keep
    # is_student=true; otherwise flip to false + rejected.
    try:
        approved_exists = (
            supabase.table("student_verifications")
            .select("id")
            .eq("user_id", attempt["user_id"])
            .eq("status", "approved")
            .limit(1)
            .execute()
        )
        if approved_exists.data:
            # Still verified via a prior approval ΓÇö don't downgrade.
            pass
        else:
            supabase.table("users").update({
                "is_student": False,
                "student_verification_status": "rejected",
            }).eq("id", attempt["user_id"]).execute()
    except Exception:
        logger.warning("users flag flip on reject failed", exc_info=True)

    row = upd.data[0]
    row["photo_signed_url"] = await _signed_url(
        supabase, row.get("photo_storage_path"), _ADMIN_SIGNED_URL_TTL_SECONDS
    )
    return StudentVerificationRecord(**row)