"""Tenders schema definitions."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


# ── Ingest (n8n scraper) ────────────────────────────────────────────────────

class TenderCreate(BaseModel):
    procuring_entity: str
    title: str
    category: str
    description: str | None = None
    requirements: str | None = None
    closing_date: datetime
    province: str = "National"
    source_url: str | None = None


class TenderIngestRequest(BaseModel):
    tenders: list[TenderCreate]


class TenderIngestErrorItem(BaseModel):
    index: int
    title: str
    reason: str


class TenderIngestResponse(BaseModel):
    ingested: int
    duplicates: int
    errors: list[TenderIngestErrorItem]


# ── Public-facing list / detail responses ───────────────────────────────────

TenderAuthenticityStatus = Literal[
    "unverified", "verified", "suspicious", "fraudulent"
]


class TenderListItem(BaseModel):
    """Lightweight tender card used in list / search views.

    Sensitive fields (contact_*, document_urls, full scope_of_work) are
    deliberately omitted — those come from GET /tenders/{id} after tier
    gating. RLS hides suspicious/fraudulent rows from non-admin selects.
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    procuring_entity: str
    procuring_entity_verified: bool = False
    category: str | None = None
    sector: str | None = None
    tender_type: str | None = None
    funding_source: str | None = None
    reference_number: str | None = None
    province: str = "National"
    closing_date: datetime
    opening_date: datetime | None = None
    pre_bid_meeting_at: datetime | None = None
    estimated_value_min_ngwee: int | None = None
    estimated_value_max_ngwee: int | None = None
    bid_security_amount_ngwee: int | None = None
    bid_security_currency: str | None = None
    document_fee_ngwee: int | None = None
    authenticity_status: TenderAuthenticityStatus = "unverified"
    is_active: bool = True
    requires_zaqa: bool = False
    created_at: datetime | None = None


class TenderListResponse(BaseModel):
    """Paginated list of tender cards.

    next_offset is the offset to pass back for the next page; None when
    the caller has reached the end. total is an estimate (Supabase head
    count); may be omitted if the count call fails — clients should
    treat None as "unknown".
    """

    items: list[TenderListItem]
    next_offset: int | None = None
    total: int | None = None


class TenderPublicPreview(BaseModel):
    """SEO-safe tender preview for anonymous crawlers and share previews.

    Deliberately omits contact_*, document_urls, eligibility_criteria, and
    evaluation_criteria — those remain behind auth + tier gating on
    GET /tenders/{id}.
    """

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    procuring_entity: str
    procuring_entity_verified: bool = False
    reference_number: str | None = None
    category: str | None = None
    sector: str | None = None
    province: str = "National"
    closing_date: datetime
    description: str | None = None
    scope_of_work: str | None = None
    authenticity_status: TenderAuthenticityStatus = "unverified"
    source_url: str | None = None
    is_active: bool = True
    requires_zaqa: bool = False


class TenderResponse(BaseModel):
    """Full tender row, returned by GET /tenders/{id}.

    Contact + document fields are PAID-TIER ONLY. The endpoint sets
    them to None for free-tier or unauthenticated callers and sets
    `tier_gated=True` so the frontend can render an upgrade prompt
    instead of empty fields.
    """

    model_config = ConfigDict(from_attributes=True)

    # Identity
    id: str
    title: str
    procuring_entity: str
    procuring_entity_verified: bool = False
    reference_number: str | None = None

    # Classification
    category: str | None = None
    sector: str | None = None
    tender_type: str | None = None
    funding_source: str | None = None

    # Content
    description: str | None = None
    requirements: str | None = None
    scope_of_work: str | None = None
    eligibility_criteria: str | None = None
    evaluation_criteria: str | None = None

    # Financials
    bid_security_amount_ngwee: int | None = None
    bid_security_currency: str | None = None
    document_fee_ngwee: int | None = None
    estimated_value_min_ngwee: int | None = None
    estimated_value_max_ngwee: int | None = None

    # Dates
    closing_date: datetime
    opening_date: datetime | None = None
    pre_bid_meeting_at: datetime | None = None

    # Location + source
    province: str = "National"
    source_url: str | None = None

    # Contact + attachments (paid tier only — gated at endpoint layer)
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    document_urls: list[dict[str, Any]] | None = None

    # Authenticity (admin-managed)
    authenticity_status: TenderAuthenticityStatus = "unverified"
    authenticity_verified_at: datetime | None = None
    authenticity_notes: str | None = None

    # Frontend hint: True when contact + documents were redacted because
    # the caller is on a free tier (or anonymous). False for paid tier.
    tier_gated: bool = False

    # Bookkeeping
    is_active: bool = True
    requires_zaqa: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
