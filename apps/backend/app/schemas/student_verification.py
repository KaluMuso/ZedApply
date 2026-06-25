"""Schemas for student verification (PR U1)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

StudentVerificationStatus = Literal["pending", "approved", "rejected"]


class StudentVerificationSubmit(BaseModel):
    """User-supplied metadata at upload time.

    The photo itself is supplied as multipart form data; this model only
    captures the text fields. Strict (extra='forbid') so typos surface.
    """
    model_config = ConfigDict(extra="forbid")

    institution_name: str | None = Field(
        None,
        min_length=2,
        max_length=200,
        description="Optional override; defaults to the selected university name.",
    )
    university_id: str = Field(..., description="FK to public.universities.")
    course_of_study: str | None = Field(None, max_length=200)
    expected_graduation_year: int | None = Field(
        None,
        ge=2020,
        le=2099,
        description="Four-digit year; loosely bounded so it survives data entry typos.",
    )


class StudentVerificationStatusResponse(BaseModel):
    """Returned by GET /me/student-verification.

    `latest` is None when the user has never submitted. When set, it
    represents the most recent attempt (so a user who was rejected and
    re-submitted sees the new pending row, not the old rejection).
    """
    model_config = ConfigDict(from_attributes=True)

    is_student: bool
    student_verification_status: StudentVerificationStatus | None
    latest: "StudentVerificationRecord | None" = None


class StudentVerificationRecord(BaseModel):
    """Per-attempt row from public.student_verifications."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    institution_name: str | None = None
    university_id: str | None = None
    course_of_study: str | None = None
    expected_graduation_year: int | None = None
    status: StudentVerificationStatus
    rejection_reason: str | None = None
    photo_signed_url: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class StudentVerificationApproveRequest(BaseModel):
    """Admin approve payload ΓÇö optional overrides for self-reported fields."""
    model_config = ConfigDict(extra="forbid")

    institution_name: str | None = Field(None, max_length=200)
    reviewer_notes: str | None = Field(None, max_length=1000)


class StudentVerificationRejectRequest(BaseModel):
    """Admin reject payload ΓÇö rejection_reason is shown to the user."""
    model_config = ConfigDict(extra="forbid")

    rejection_reason: str = Field(..., min_length=3, max_length=500)
    reviewer_notes: str | None = Field(None, max_length=1000)


class StudentVerificationAdminQueueItem(BaseModel):
    """Admin queue card. Lighter than full record + carries user identity."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    user_email: str | None = None
    user_full_name: str | None = None
    user_phone: str | None = None
    institution_name: str | None = None
    university_id: str | None = None
    course_of_study: str | None = None
    expected_graduation_year: int | None = None
    status: StudentVerificationStatus
    photo_signed_url: str | None = None
    created_at: datetime


class StudentVerificationAdminQueueResponse(BaseModel):
    """Paginated admin queue."""
    items: list[StudentVerificationAdminQueueItem]
    next_offset: int | None = None
    total: int | None = None


# Pydantic v2 needs explicit forward-ref resolution for self-referencing
# fields in some import orders.
StudentVerificationStatusResponse.model_rebuild()