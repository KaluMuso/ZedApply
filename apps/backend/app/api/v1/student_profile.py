"""Student onboarding profile ΓÇö GET/PATCH /me/student-profile (PR U2)."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.deps import get_current_user_id, get_supabase
from app.schemas.student_profile import (
    StudentProfileResponse,
    StudentProfileUniversity,
    StudentProfileUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/me/student-profile", tags=["Student Profile"])

_USER_SELECT = (
    "is_student, student_verification_status, student_onboarding_completed, "
    "university_id, study_field, year_of_study, expected_graduation_date, "
    "universities(id, name, slug, short_name)"
)


def _embed_university(row: dict[str, Any]) -> StudentProfileUniversity | None:
    embed = row.get("universities")
    if isinstance(embed, dict) and embed.get("id"):
        return StudentProfileUniversity(
            id=str(embed["id"]),
            name=str(embed["name"]),
            slug=str(embed["slug"]),
            short_name=embed.get("short_name"),
        )
    return None


def _to_response(row: dict[str, Any]) -> StudentProfileResponse:
    return StudentProfileResponse(
        is_student=bool(row.get("is_student")),
        student_verification_status=row.get("student_verification_status"),
        student_onboarding_completed=bool(row.get("student_onboarding_completed")),
        university_id=row.get("university_id"),
        university=_embed_university(row),
        study_field=row.get("study_field"),
        year_of_study=row.get("year_of_study"),
        expected_graduation_date=row.get("expected_graduation_date"),
    )


async def _fetch_profile_row(user_id: str, supabase: Client) -> dict[str, Any]:
    res = (
        supabase.table("users")
        .select(_USER_SELECT)
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return res.data[0]


async def _resolve_university(
    university_id: str | None, supabase: Client
) -> dict[str, Any] | None:
    if not university_id:
        return None
    res = (
        supabase.table("universities")
        .select("id, name, slug, short_name, is_active")
        .eq("id", university_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Unknown university.")
    row = res.data[0]
    if not row.get("is_active", True):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="University is inactive.")
    return row


@router.get("", response_model=StudentProfileResponse)
async def get_student_profile(
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> StudentProfileResponse:
    row = await _fetch_profile_row(current_user_id, supabase)
    return _to_response(row)


@router.patch("", response_model=StudentProfileResponse)
async def update_student_profile(
    body: StudentProfileUpdate,
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> StudentProfileResponse:
    if body.is_student:
        if not body.university_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="university_id is required when is_student is true.",
            )
        if not body.study_field or not body.study_field.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="study_field is required when is_student is true.",
            )
        await _resolve_university(body.university_id, supabase)
    else:
        body = body.model_copy(
            update={
                "university_id": None,
                "study_field": None,
                "year_of_study": None,
                "expected_graduation_date": None,
            }
        )

    patch = {
        "is_student": body.is_student,
        "student_onboarding_completed": body.student_onboarding_completed,
        "university_id": body.university_id,
        "study_field": body.study_field.strip() if body.study_field else None,
        "year_of_study": body.year_of_study,
        "expected_graduation_date": (
            body.expected_graduation_date.isoformat() if body.expected_graduation_date else None
        ),
    }
    if not body.is_student:
        patch["student_verification_status"] = None

    try:
        supabase.table("users").update(patch).eq("id", current_user_id).execute()
    except Exception as exc:
        logger.exception("student profile update failed user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save student profile.",
        ) from exc

    row = await _fetch_profile_row(current_user_id, supabase)
    return _to_response(row)