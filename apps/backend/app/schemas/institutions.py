"""Schemas for the government skills pipeline / institution portal."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

InstitutionType = Literal[
    "university",
    "tvet",
    "trades_college",
    "vocational_centre",
    "youth_resource_centre",
    "government_agency",
    "ngo",
    "other",
]

InstitutionMemberRole = Literal["student", "counselor", "admin"]
InstitutionMemberStatus = Literal["invited", "active", "graduated", "withdrawn"]
CohortStatus = Literal["draft", "active", "graduated", "archived"]
PlacementType = Literal[
    "employment",
    "apprenticeship",
    "internship",
    "industrial_attachment",
    "graduate_placement",
]


class InstitutionCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=256)
    institution_type: InstitutionType = "tvet"
    province: str | None = Field(None, max_length=64)
    district: str | None = Field(None, max_length=64)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(None, pattern=r"^\+260[0-9]{9}$")
    website: str | None = Field(None, max_length=512)
    partner_program: str | None = Field(
        None,
        max_length=128,
        description="E.g. nap, teveta, constituency_skills",
    )


class InstitutionUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=256)
    institution_type: InstitutionType | None = None
    province: str | None = None
    district: str | None = None
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(None, pattern=r"^\+260[0-9]{9}$")
    website: str | None = None
    partner_program: str | None = None
    is_active: bool | None = None


class InstitutionPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    institution_type: InstitutionType
    province: str | None = None
    district: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    website: str | None = None
    partner_program: str | None = None
    is_active: bool = True
    created_at: datetime | None = None


class InstitutionListResponse(BaseModel):
    items: list[InstitutionPublic]
    total: int | None = None


class CohortCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=128)
    label: str | None = Field(None, max_length=64)
    program_type: str | None = Field(None, max_length=128)
    graduation_date: date | None = None
    expected_headcount: int | None = Field(None, ge=1, le=10000)
    status: CohortStatus = "active"


class CohortPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    institution_id: str
    name: str
    label: str | None = None
    program_type: str | None = None
    graduation_date: date | None = None
    status: CohortStatus
    expected_headcount: int | None = None
    created_at: datetime | None = None


class CohortImportRow(BaseModel):
    phone: str = Field(..., pattern=r"^\+260[0-9]{9}$")
    email: EmailStr | None = None
    full_name: str | None = Field(None, min_length=2, max_length=128)


class CohortImportResponse(BaseModel):
    invites_created: int = 0
    members_linked: int = 0
    skipped: int = 0
    errors: list[str] = Field(default_factory=list)


class InstitutionInvitePublic(BaseModel):
    token: str
    invite_url: str
    phone: str | None = None
    email: str | None = None
    full_name: str | None = None
    expires_at: datetime


class InstitutionMemberPublic(BaseModel):
    id: str
    user_id: str
    institution_id: str
    cohort_id: str | None = None
    role: InstitutionMemberRole
    status: InstitutionMemberStatus
    joined_at: datetime | None = None
    full_name: str | None = None
    phone: str | None = None


class InstitutionMeResponse(BaseModel):
    institution: InstitutionPublic
    my_role: InstitutionMemberRole
    cohorts: list[CohortPublic] = Field(default_factory=list)


class CohortAnalytics(BaseModel):
    cohort_id: str
    cohort_name: str
    total_students: int = 0
    active_students: int = 0
    graduated_students: int = 0
    invited_students: int = 0
    cv_uploaded: int = 0
    first_match: int = 0
    applied: int = 0
    placed: int = 0
    placement_rate: float | None = None
    apprenticeship_placed: int = 0
    internship_placed: int = 0


class BatchMatchCohortResponse(BaseModel):
    cohort_id: str
    users_processed: int
    matches_created: int
    error_count: int


class AssignCounselorBody(BaseModel):
    user_id: str
    role: InstitutionMemberRole = "counselor"
