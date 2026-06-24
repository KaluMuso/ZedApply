"""Schemas for companies + procurement_sources (PR Y1b)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.schemas.jobs import Job

CompanySizeBand = Literal[
    "micro", "small", "medium", "large", "very_large", "unknown"
]


class CompanyPublic(BaseModel):
    """Returned by GET /companies and GET /companies/{slug}.

    Fields the public sees. careers_page_url and email_contacts are
    EXCLUDED here — they're only returned by the authenticated admin
    response model below. This way an anonymous request can't snowball
    those fields by guessing query params.
    """
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    industry: str | None = None
    application_method: str | None = None
    provinces: list[str] = []
    districts: list[str] = []
    employee_count_band: CompanySizeBand = "unknown"
    raw_employee_count: str | None = None
    linkedin_url: str | None = None
    facebook_url: str | None = None
    website: str | None = None
    vacancy_frequency: str | None = None
    summary: str | None = None
    logo_storage_path: str | None = None
    logo_url: str | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CompanyAdmin(CompanyPublic):
    """Admin response — includes the redacted fields."""
    careers_page_url: str | None = None
    email_contacts: list[str] = []


class CompanyListResponse(BaseModel):
    items: list[CompanyPublic]
    next_offset: int | None = None
    total: int | None = None


class CompanyJobsResponse(BaseModel):
    """Returned by GET /companies/{slug}/jobs.

    Splits a company's publicly-listable jobs into currently-open roles and
    recently-closed/archived ones so the company profile page can show both
    its active openings and a sense of how frequently it hires.
    """

    company: CompanyPublic
    open_jobs: list[Job] = []
    closed_jobs: list[Job] = []
    open_count: int = 0
    closed_count: int = 0


class ProcurementSourcePublic(BaseModel):
    """Public shape for /procurement-sources."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    industry: str | None = None
    provinces: list[str] = []
    districts: list[str] = []
    website: str | None = None
    tender_url: str | None = None
    grant_url: str | None = None
    supplier_registration_url: str | None = None
    opportunity_types: list[str] = []
    update_frequency: str | None = None
    priority_score: int | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProcurementSourceAdmin(ProcurementSourcePublic):
    """Admin shape — exposes contact email + scraping difficulty + notes."""
    contact_email: str | None = None
    scraping_difficulty: str | None = None
    notes: str | None = None


class ProcurementSourceListResponse(BaseModel):
    items: list[ProcurementSourcePublic]
    next_offset: int | None = None
    total: int | None = None


class CsvImportErrorItem(BaseModel):
    index: int
    name: str | None = None
    reason: str


class CsvImportResponse(BaseModel):
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[CsvImportErrorItem] = []
