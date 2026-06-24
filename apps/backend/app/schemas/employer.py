"""Pydantic models for the employer portal API."""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, model_validator


class EmployerSizeBand(str, Enum):
    s1_10 = "1-10"
    s11_50 = "11-50"
    s51_200 = "51-200"
    s201_1000 = "201-1000"
    s1000_plus = "1000+"


class EmployerUserRole(str, Enum):
    owner = "owner"
    admin = "admin"
    recruiter = "recruiter"
    viewer = "viewer"


class EmployerTier(str, Enum):
    lite = "lite"
    pro = "pro"


class ContactChannel(str, Enum):
    whatsapp = "whatsapp"
    email = "email"
    both = "both"


# Prices in ngwee (K500 = 50000, K2500 = 250000).
EMPLOYER_TIER_PRICES: dict[str, int] = {
    "lite": 50000,
    "pro": 250000,
}

EMPLOYER_CONTACT_LIMITS: dict[str, int] = {
    "lite": 5,
    "pro": 99999,
}

# Pay-per-job listing (F9). K500 per post — same nominal price as Lite monthly
# in the birds-eye doc; distinct product from the contact subscription.
EMPLOYER_JOB_POST_PRICE_NGWEE: int = 50000

# Pay-per-qualified-shortlist pack (F9b). K2,500 for 20 CV unlocks (birds-eye doc).
EMPLOYER_SHORTLIST_PACK_PRICE_NGWEE: int = 250000
EMPLOYER_SHORTLIST_PACK_CREDITS: int = 20
EMPLOYER_SHORTLIST_MIN_MATCH_SCORE: float = 35.0


class EmployerRegisterBody(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=200)
    industry: Optional[str] = Field(None, max_length=120)
    size_band: Optional[EmployerSizeBand] = None
    website: Optional[str] = Field(None, max_length=500)


class EmployerSummary(BaseModel):
    id: str
    company_name: str
    industry: Optional[str] = None
    size_band: Optional[str] = None
    website: Optional[str] = None
    verified: bool = False
    created_at: Optional[datetime] = None


class EmployerSeat(BaseModel):
    id: str
    user_id: str
    role: EmployerUserRole
    invited_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    invite_email: Optional[str] = None


class EmployerMeResponse(BaseModel):
    employer: EmployerSummary
    seats: list[EmployerSeat]
    my_role: EmployerUserRole


class EmployerInviteBody(BaseModel):
    email: EmailStr
    role: EmployerUserRole = EmployerUserRole.recruiter


class EmployerInviteResponse(BaseModel):
    seat_id: str
    email: str
    role: EmployerUserRole
    message: str


class CandidatePreview(BaseModel):
    candidate_id: str
    headline: Optional[str] = None
    location: Optional[str] = None
    years_experience: Optional[int] = None
    skills: list[str] = Field(default_factory=list)
    match_hint: Optional[str] = None


class CandidateSearchResponse(BaseModel):
    results: list[CandidatePreview]
    total: int


class ContactRequestBody(BaseModel):
    message_text: str = Field(..., min_length=10, max_length=2000)
    channel: ContactChannel = ContactChannel.both


class ContactRequestRow(BaseModel):
    id: str
    candidate_user_id: str
    message_text: str
    channel: str
    sent_at: Optional[datetime] = None
    candidate_responded_at: Optional[datetime] = None
    candidate_consented: Optional[bool] = None
    status: str
    candidate_phone: Optional[str] = None
    candidate_email: Optional[str] = None
    candidate_name: Optional[str] = None


class ContactStatusSummary(BaseModel):
    pending: int = 0
    consented: int = 0
    declined: int = 0
    expired: int = 0
    draft: int = 0
    unavailable: int = 0
    total: int = 0


class EmployerContactsResponse(BaseModel):
    contacts: list[ContactRequestRow]
    total: int
    summary: ContactStatusSummary


class EmployerSubscriptionResponse(BaseModel):
    tier: Optional[EmployerTier] = None
    status: str
    active: bool
    current_period_end: Optional[datetime] = None
    contacts_used: int = 0
    contacts_limit: int = 0
    price_ngwee: int = 0


class EmployerCheckoutBody(BaseModel):
    tier: EmployerTier


class EmployerCheckoutResponse(BaseModel):
    reference: str
    amount_ngwee: int
    tier: EmployerTier
    public_key: str
    label: str = "ZedApply Employer"


class EmployerVerifyPaymentBody(BaseModel):
    reference: str = Field(..., min_length=8, max_length=128)
    tier: EmployerTier


class EmployerVerifyPaymentResponse(BaseModel):
    status: str
    tier: str
    reference: str
    message: str


class EmployerJobCreateBody(BaseModel):
    title: str = Field(..., min_length=3, max_length=500)
    description: str = Field(..., min_length=20, max_length=5000)
    location: Optional[str] = Field(None, max_length=255)
    apply_url: Optional[str] = Field(None, max_length=2000)
    apply_email: Optional[str] = Field(None, max_length=255)
    contact_phone: Optional[str] = Field(None, max_length=20)
    skills_required: list[str] = Field(default_factory=list, max_length=50)
    employment_type: Optional[str] = Field(None, max_length=32)
    work_arrangement: Optional[str] = Field(None, max_length=32)
    closing_date: Optional[date] = None

    @model_validator(mode="after")
    def _apply_path_required(self) -> "EmployerJobCreateBody":
        has_url = bool(self.apply_url and self.apply_url.strip())
        has_email = bool(self.apply_email and self.apply_email.strip())
        has_phone = bool(self.contact_phone and self.contact_phone.strip())
        if not (has_url or has_email or has_phone):
            raise ValueError(
                "At least one of apply_url, apply_email, or contact_phone is required"
            )
        if has_url and has_email:
            raise ValueError("Provide apply_url or apply_email, not both")
        return self


class EmployerJobRow(BaseModel):
    id: str
    title: str
    company: Optional[str] = None
    location: Optional[str] = None
    is_active: bool = False
    listing_paid_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    apply_url: Optional[str] = None
    apply_email: Optional[str] = None
    contact_phone: Optional[str] = None


class EmployerJobListResponse(BaseModel):
    jobs: list[EmployerJobRow]
    total: int


class EmployerJobCheckoutResponse(BaseModel):
    job_id: str
    reference: str
    amount_ngwee: int
    public_key: str
    label: str = "ZedApply Job Listing"


class EmployerJobVerifyPaymentBody(BaseModel):
    reference: str = Field(..., min_length=8, max_length=128)


class EmployerJobVerifyPaymentResponse(BaseModel):
    status: str
    job_id: str
    reference: str
    message: str


class EmployerShortlistCreditsResponse(BaseModel):
    credits_balance: int = 0
    credits_purchased_total: int = 0
    pack_price_ngwee: int = EMPLOYER_SHORTLIST_PACK_PRICE_NGWEE
    pack_credits: int = EMPLOYER_SHORTLIST_PACK_CREDITS


class EmployerShortlistCheckoutResponse(BaseModel):
    reference: str
    amount_ngwee: int
    credits: int
    public_key: str
    label: str = "ZedApply Shortlist Pack"


class EmployerShortlistVerifyPaymentBody(BaseModel):
    reference: str = Field(..., min_length=8, max_length=128)


class EmployerShortlistVerifyPaymentResponse(BaseModel):
    status: str
    reference: str
    credits_added: int
    credits_balance: int
    message: str


class JobShortlistCandidate(BaseModel):
    candidate_id: str
    match_id: Optional[str] = None
    match_score: float
    unlocked: bool = False
    headline: Optional[str] = None
    location: Optional[str] = None
    years_experience: Optional[int] = None
    skills: list[str] = Field(default_factory=list)
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    match_hint: Optional[str] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None


class JobShortlistResponse(BaseModel):
    job_id: str
    job_title: str
    candidates: list[JobShortlistCandidate]
    total: int
    unlocked_count: int
    credits_balance: int


class UnlockShortlistCandidateResponse(BaseModel):
    candidate: JobShortlistCandidate
    credits_balance: int
    message: str
