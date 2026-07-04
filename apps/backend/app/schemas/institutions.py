"""Pydantic schemas for training institutions and cohorts."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class InstitutionType(str, Enum):
    TEVETA = "teveta"
    TECHNICAL_COLLEGE = "technical_college"
    TRADE_SCHOOL = "trade_school"
    YOUTH_RESOURCE_CENTRE = "youth_resource_centre"
    GOVERNMENT_PROGRAM = "government_program"
    NAP_APPRENTICESHIP = "nap_apprenticeship"


class InstitutionAdminRole(str, Enum):
    OWNER = "owner"
    ADMIN = "admin"
    COORDINATOR = "coordinator"
    VIEWER = "viewer"


class CohortStatus(str, Enum):
    DRAFT = "draft"
    IMPORTING = "importing"
    ACTIVE = "active"
    GRADUATED = "graduated"
    ARCHIVED = "archived"


class PlacementStatus(str, Enum):
    PENDING = "pending"
    MATCHED = "matched"
    PLACED = "placed"
    EMPLOYED = "employed"
    NOT_SEEKING = "not_seeking"


class TrainingInstitutionRow(BaseModel):
    id: str
    name: str
    slug: str
    institution_type: InstitutionType
    province: str | None = None
    district: str | None = None
    address: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    website: str | None = None
    programs: list[str] = Field(default_factory=list)
    is_verified: bool = False
    created_at: datetime | None = None


class TrainingInstitutionListResponse(BaseModel):
    items: list[TrainingInstitutionRow]
    total: int


class InstitutionCreateBody(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    institution_type: InstitutionType
    province: str | None = Field(None, max_length=100)
    district: str | None = Field(None, max_length=100)
    address: str | None = Field(None, max_length=500)
    contact_email: str | None = Field(None, max_length=255)
    contact_phone: str | None = Field(None, max_length=20)
    website: str | None = Field(None, max_length=500)
    programs: list[str] = Field(default_factory=list, max_length=50)


class CohortCreateBody(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    program_name: str | None = Field(None, max_length=255)
    graduation_year: int | None = Field(None, ge=2020, le=2040)
    expected_size: int | None = Field(None, ge=1, le=10000)


class CohortImportRow(BaseModel):
    phone: str = Field(..., pattern=r"^\+260[0-9]{9}$")
    email: str | None = None
    full_name: str | None = None


class InstitutionCohortRow(BaseModel):
    id: str
    institution_id: str
    name: str
    program_name: str | None = None
    graduation_year: int | None = None
    expected_size: int | None = None
    status: CohortStatus
    member_count: int = 0
    created_at: datetime | None = None


class CohortMemberRow(BaseModel):
    id: str
    cohort_id: str
    user_id: str | None = None
    student_number: str | None = None
    full_name: str
    phone: str
    email: str | None = None
    program: str | None = None
    trade: str | None = None
    year_of_study: int | None = None
    skills: list[str] = Field(default_factory=list)
    placement_status: PlacementStatus
    onboarding_whatsapp_sent_at: datetime | None = None
    matched_at: datetime | None = None
    placed_at: datetime | None = None


class CohortImportResult(BaseModel):
    import_id: str
    cohort_id: str
    status: str
    row_count: int
    processed_count: int
    error_count: int
    errors: list[str] = Field(default_factory=list)


class InstitutionDashboardStats(BaseModel):
    institution_id: str
    institution_name: str
    total_students: int
    placement_rate_pct: float
    matched_count: int
    placed_count: int
    employed_count: int
    pending_count: int
    avg_time_to_placement_days: float | None = None
    top_trades: list[dict[str, int]] = Field(default_factory=list)
    sector_demand: list[dict[str, int]] = Field(default_factory=list)
    geographic_distribution: list[dict[str, int]] = Field(default_factory=list)


class EmployerCohortRequestBody(BaseModel):
    institution_id: str | None = None
    program_trade: str = Field(..., min_length=2, max_length=255)
    headcount: int = Field(..., ge=1, le=500)
    placement_type: Literal[
        "apprenticeship", "internship", "industrial_attachment", "graduate_placement"
    ]
    message: str | None = Field(None, max_length=2000)


class EmployerShortlistBody(BaseModel):
    cohort_member_id: str
    note: str | None = Field(None, max_length=500)


class ApprenticeshipJobRow(BaseModel):
    id: str
    title: str
    company: str | None = None
    location: str | None = None
    employment_type: str | None = None
    closing_date: str | None = None
    apply_url: str | None = None


class ApprenticeshipListResponse(BaseModel):
    items: list[ApprenticeshipJobRow]
    next_offset: int | None = None


class InstitutionSummary(BaseModel):
    id: str
    name: str
    slug: str
    institution_type: str
    province: str | None = None
    is_active: bool = True


class InstitutionMeCohort(BaseModel):
    id: str
    institution_id: str
    name: str
    label: str | None = None
    program_type: str | None = None
    graduation_date: str | None = None
    status: str
    expected_headcount: int | None = None


class InstitutionMeResponse(BaseModel):
    institution: InstitutionSummary
    my_role: str
    cohorts: list[InstitutionMeCohort] = Field(default_factory=list)


class CohortAnalytics(BaseModel):
    cohort_id: str
    cohort_name: str
    total_students: int
    active_students: int
    graduated_students: int
    invited_students: int
    cv_uploaded: int
    first_match: int
    applied: int
    placed: int
    placement_rate: float | None = None
    apprenticeship_placed: int
    internship_placed: int
    total: int | None = None


def normalize_zm_phone(raw: str) -> str:
    """Normalize to +260XXXXXXXXX or raise ValueError."""
    import re

    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("260"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 9:
        raise ValueError(f"Invalid Zambian phone: {raw!r}")
    return f"+260{digits}"
