"""User-facing student verification endpoints (PR U1).

Routes:
  POST   /me/student-verification        ΓÇö upload student ID + metadata
  GET    /me/student-verification        ΓÇö read own status + latest attempt
  DELETE /me/student-verification        ΓÇö clear own pending attempt (cancels)

The photo is stored in the 'student-ids' Supabase Storage bucket. Bucket
must be created and configured private (admin-only signed URL access).
See PR description for the one-time setup command.
"""
from __future__ import annotations

import json
import logging
import secrets
from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.concurrency import run_in_threadpool
from supabase import Client

from app.core.deps import get_current_user_id, get_supabase
from app.schemas.student_verification import (
    StudentVerificationRecord,
    StudentVerificationStatusResponse,
    StudentVerificationSubmit,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/me/student-verification", tags=["Student Verification"])

# Bucket name for storing student ID photos. Private ΓÇö only signed URLs.
_STUDENT_ID_BUCKET = "student-ids"

# Photo upload constraints. 5 MB ceiling because student IDs are usually
# ~300 KB and we don't want 10 MB phone photos eating storage.
_MAX_PHOTO_BYTES = 5 * 1024 * 1024

# Accepted content types for the photo. Kept narrow on purpose ΓÇö admin
# reviewers should not be asked to look at weird file formats.
_ACCEPTED_PHOTO_CONTENT_TYPES = frozenset({
    "image/jpeg", "image/jpg", "image/png", "image/webp",
})

# Signed-URL TTL for the user reading their own attempt back. The admin
# queue uses a different (longer) TTL because admins click rows on
# their own schedule. Both bounded to avoid leaks via copy-pasted URLs.
_USER_SIGNED_URL_TTL_SECONDS = 60 * 60  # 1 hour


async def _generate_signed_url(supabase: Client, path: str, ttl: int) -> str | None:
    """Best-effort signed URL. Returns None on failure (never raises)."""
    if not path:
        return None
    try:
        result = supabase.storage.from_(_STUDENT_ID_BUCKET).create_signed_url(path, ttl)
        # supabase-py returns {'signedURL': ...} or similar; defend against both.
        if isinstance(result, dict):
            return result.get("signedURL") or result.get("signed_url")
        return None
    except Exception:
        logger.warning("signed URL generation failed for %s", path, exc_info=True)
        return None


@router.post("", response_model=StudentVerificationRecord, status_code=status.HTTP_201_CREATED)
async def submit_student_verification(
    metadata: str = Form(
        ...,
        description="JSON-encoded StudentVerificationSubmit payload "
        "(institution_name required; course_of_study + expected_graduation_year optional).",
    ),
    photo: UploadFile = File(
        ...,
        description="Student ID photo ΓÇö JPEG/PNG/WebP, max 5 MB.",
    ),
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> StudentVerificationRecord:
    """Submit a new student verification attempt.

    On success:
      - Inserts a 'pending' row into student_verifications.
      - Sets users.is_student=true and users.student_verification_status='pending'
        so other endpoints can read the user's claim without joining.
      - Returns the record with a 1-hour signed photo URL.

    A user may submit multiple attempts (e.g., after a rejection). Each
    attempt is its own row; the LATEST row drives the user's effective
    status.
    """
    try:
        parsed = StudentVerificationSubmit.model_validate_json(metadata)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid metadata JSON: {exc}",
        ) from exc

    uni_res = (
        supabase.table("universities")
        .select("id, name, is_active")
        .eq("id", parsed.university_id)
        .limit(1)
        .execute()
    )
    if not uni_res.data or not uni_res.data[0].get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unknown or inactive university.",
        )
    university = uni_res.data[0]
    institution_name = parsed.institution_name or university.get("name")

    # Photo size + content-type checks.
    if photo.content_type not in _ACCEPTED_PHOTO_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Photo must be one of: {sorted(_ACCEPTED_PHOTO_CONTENT_TYPES)}",
        )
    photo_bytes = await photo.read()
    if len(photo_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty photo upload.")
    if len(photo_bytes) > _MAX_PHOTO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Photo exceeds {_MAX_PHOTO_BYTES // (1024 * 1024)} MB.",
        )

    # Storage path: users/{user_id}/{random}.{ext}. Random suffix means a
    # re-upload doesn't clobber the previous attempt's file ΓÇö admin can
    # still re-check rejected uploads. Extension inferred from MIME type
    # so weird file extensions in the user's filename don't propagate.
    ext_by_type = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
    }
    ext = ext_by_type.get(photo.content_type or "", "bin")
    rand = secrets.token_urlsafe(12)
    storage_path = f"users/{current_user_id}/{rand}.{ext}"

    # Upload. supabase-py raises on failure, so we wrap explicitly.
    try:
        await run_in_threadpool(
            supabase.storage.from_(_STUDENT_ID_BUCKET).upload,
            storage_path,
            photo_bytes,
            {"content-type": photo.content_type or "application/octet-stream"},
        )
    except Exception as exc:
        logger.exception("student_verification photo upload failed user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not upload photo. Please try again.",
        ) from exc

    # Insert row.
    insert_payload = {
        "user_id": current_user_id,
        "university_id": parsed.university_id,
        "institution_name": institution_name,
        "course_of_study": parsed.course_of_study,
        "expected_graduation_year": parsed.expected_graduation_year,
        "photo_storage_path": storage_path,
        "status": "pending",
    }
    try:
        ins = supabase.table("student_verifications").insert(insert_payload).execute()
    except Exception as exc:
        # Roll back the storage upload ΓÇö leaving an orphan file is messy
        # for admin storage audits.
        try:
            supabase.storage.from_(_STUDENT_ID_BUCKET).remove([storage_path])
        except Exception:
            logger.warning("orphan-cleanup failed for %s", storage_path, exc_info=True)
        logger.exception("student_verifications insert failed user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save verification record.",
        ) from exc
    if not ins.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Verification record insert returned empty.",
        )
    row = ins.data[0]

    # Flip the user-level flag so other endpoints don't have to join.
    try:
        user_patch: dict = {
            "is_student": True,
            "student_verification_status": "pending",
            "student_onboarding_completed": True,
            "university_id": parsed.university_id,
        }
        if parsed.course_of_study:
            user_patch["study_field"] = parsed.course_of_study
        if parsed.expected_graduation_year:
            user_patch["expected_graduation_date"] = f"{parsed.expected_graduation_year}-12-31"
        supabase.table("users").update(user_patch).eq("id", current_user_id).execute()
    except Exception:
        # Soft-fail: the verifications row is the source of truth. Worst case
        # the admin approves and the users.is_student stays False; the
        # /approve endpoint sets it explicitly anyway.
        logger.warning("users.is_student flag flip failed user=%s", current_user_id, exc_info=True)

    signed = await _generate_signed_url(supabase, storage_path, _USER_SIGNED_URL_TTL_SECONDS)
    row["photo_signed_url"] = signed
    return StudentVerificationRecord(**row)


@router.get("", response_model=StudentVerificationStatusResponse)
async def get_student_verification_status(
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> StudentVerificationStatusResponse:
    """Read the current student verification state for the authenticated user."""
    # User-level flags
    try:
        u = (
            supabase.table("users")
            .select("is_student, student_verification_status")
            .eq("id", current_user_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.exception("user fetch failed user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not read user state.",
        ) from exc
    if not u.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    user_row = u.data[0]

    # Latest attempt (if any)
    try:
        v = (
            supabase.table("student_verifications")
            .select("id, institution_name, university_id, course_of_study, expected_graduation_year, "
                    "status, rejection_reason, photo_storage_path, created_at, reviewed_at")
            .eq("user_id", current_user_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.exception("student_verifications read failed user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not read verification history.",
        ) from exc

    latest = None
    if v.data:
        row = v.data[0]
        signed = await _generate_signed_url(
            supabase, row.get("photo_storage_path") or "", _USER_SIGNED_URL_TTL_SECONDS
        )
        latest = StudentVerificationRecord(
            id=row["id"],
            institution_name=row.get("institution_name"),
            university_id=row.get("university_id"),
            course_of_study=row.get("course_of_study"),
            expected_graduation_year=row.get("expected_graduation_year"),
            status=row["status"],
            rejection_reason=row.get("rejection_reason"),
            photo_signed_url=signed,
            created_at=row["created_at"],
            reviewed_at=row.get("reviewed_at"),
        )

    return StudentVerificationStatusResponse(
        is_student=bool(user_row.get("is_student")),
        student_verification_status=user_row.get("student_verification_status"),
        latest=latest,
    )


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_pending_verification(
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
):
    """Cancel a pending student verification attempt.

    Only the most recent attempt is cancelable, and only while pending.
    Approved attempts can't be self-revoked (admin contact required).
    Rejected attempts don't need cancellation.

    NOTE: response_class=Response is needed alongside the 204 status_code
    in FastAPI 0.111+; see feedback_zedcv_fastapi_204_response_class.
    """
    from fastapi import Response

    try:
        latest = (
            supabase.table("student_verifications")
            .select("id, status, photo_storage_path")
            .eq("user_id", current_user_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not load pending attempt.",
        ) from exc

    if not latest.data:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    row = latest.data[0]
    if row["status"] != "pending":
        # Don't 4xx: idempotent cancel.
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    # Delete the row and the storage object. RLS keeps users from
    # deleting attempts that aren't theirs.
    try:
        supabase.table("student_verifications").delete().eq("id", row["id"]).eq(
            "user_id", current_user_id
        ).execute()
    except Exception:
        logger.warning("student_verifications delete failed", exc_info=True)
    try:
        if row.get("photo_storage_path"):
            supabase.storage.from_(_STUDENT_ID_BUCKET).remove([row["photo_storage_path"]])
    except Exception:
        logger.warning("storage delete failed for %s", row.get("photo_storage_path"), exc_info=True)

    # Re-derive users flags: are there any approved attempts still?
    try:
        approved = (
            supabase.table("student_verifications")
            .select("id")
            .eq("user_id", current_user_id)
            .eq("status", "approved")
            .limit(1)
            .execute()
        )
        if not approved.data:
            supabase.table("users").update({
                "is_student": False,
                "student_verification_status": None,
            }).eq("id", current_user_id).execute()
    except Exception:
        logger.warning("flag rollback failed", exc_info=True)

    return Response(status_code=status.HTTP_204_NO_CONTENT)