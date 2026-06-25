"""Student onboarding profile ΓÇö GET/PATCH /me/student-profile (PR U2)."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.student_verification import StudentVerificationStatus


class StudentProfileUniversity(BaseModel):
    id: str
    name: str
    slug: str
    short_name: str | None = None


class StudentProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    is_student: bool
    student_verification_status: StudentVerificationStatus | None
    student_onboarding_completed: bool
    university_id: str | None = None
    university: StudentProfileUniversity | None = None
    study_field: str | None = None
    year_of_study: int | None = None
    expected_graduation_date: date | None = None


class StudentProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_student: bool
    student_onboarding_completed: bool = True
    university_id: str | None = None
    study_field: str | None = Field(None, max_length=200)
    year_of_study: int | None = Field(None, ge=1, le=8)
    expected_graduation_date: date | None = None