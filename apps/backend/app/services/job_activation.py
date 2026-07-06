"""Job listing activation and review-queue rules (Track 4e)."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional

from pydantic import BaseModel

_EMAIL_RE = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE
)
_URL_RE = re.compile(
    r"\b(?:https?://|www\.)\S+|\b[A-Z0-9.-]+\.[A-Z]{2,}(?:/\S*)?", re.IGNORECASE
)
_PHONE_RE = re.compile(r"(?:\+?260|0)?[79]\d{8}\b")


def instructions_text_has_contact(value: str | None) -> bool:
    """True when free-text application instructions contain email, URL, or phone."""
    if not value:
        return False
    return bool(
        _EMAIL_RE.search(value) or _URL_RE.search(value) or _PHONE_RE.search(value)
    )


class ReviewState(BaseModel):
    is_active: bool = True
    is_review_required: bool = False
    review_reason: Optional[str] = None
    admin_review_reason: Optional[str] = None


def _has_apply_path(
    apply_url: str | None,
    apply_email: str | None,
    contact_phone: str | None = None,
) -> bool:
    return bool(
        (apply_url and str(apply_url).strip())
        or (apply_email and str(apply_email).strip())
        or (contact_phone and str(contact_phone).strip())
    )


# Content-quality gates: jobs below these floors publish (when they have an
# apply path) but land in the admin review queue instead of sailing through.
MIN_SKILLS_COUNT = 3
QUALITY_REVIEW_REASONS: frozenset[str] = frozenset(
    {"thin_content", "insufficient_skills", "tender_notice"}
)

# Procurement notices scraped from job boards pollute matching (a "Tender for
# Construction of a Classroom Block" is not a job). They belong in the tenders
# pipeline, so review-gate anything whose title reads like one.
_TENDER_TITLE_RE = re.compile(
    r"^(re-?advertised[:\s-]*)?"
    r"(invitation to tender|tender\s+(for|no\.?|notice|ref)|"
    r"request for (proposal|quotation)|rfp\b|rfq\b|"
    r"expression of interest|eoi\b|supplier registration|"
    r"consultancy.*database registration|supply and delivery)",
    re.IGNORECASE,
)


def looks_like_tender_notice(title: str | None) -> bool:
    return bool(title and _TENDER_TITLE_RE.search(title.strip()))


def _quality_reasons(
    description: str | None,
    skills_count: int | None,
    title: str | None = None,
) -> list[str]:
    from app.services.job_quality import THIN_DESCRIPTION_THRESHOLD

    reasons: list[str] = []
    if looks_like_tender_notice(title):
        reasons.append("tender_notice")
    if description is not None and len(description.strip()) < THIN_DESCRIPTION_THRESHOLD:
        reasons.append("thin_content")
    if skills_count is not None and skills_count < MIN_SKILLS_COUNT:
        reasons.append("insufficient_skills")
    return reasons


def compute_review_state(
    *,
    apply_url: str | None,
    apply_email: str | None,
    contact_phone: str | None = None,
    closing_date: date | str | None,
    application_instructions: str | None = None,
    instructions_have_contact: bool = False,
    admin_published: bool | None = None,
    description: str | None = None,
    skills_count: int | None = None,
    title: str | None = None,
) -> ReviewState:
    """Apply Track 4e visibility rules for ingest and admin promote.

    ``description``/``skills_count`` are opt-in quality gates: ``None`` means
    "not evaluated" so callers that never scrape content keep legacy behavior.
    """
    has_instruction_contact = instructions_have_contact or instructions_text_has_contact(
        application_instructions
    )
    has_apply = (
        _has_apply_path(apply_url, apply_email, contact_phone)
        or has_instruction_contact
        or admin_published is True
    )
    has_deadline = closing_date is not None and str(closing_date).strip() != ""

    reasons: list[str] = []
    if not has_apply:
        reasons.append("no_apply_path")
    if not has_deadline:
        reasons.append("no_deadline")
    quality = _quality_reasons(description, skills_count, title)

    if not reasons and not quality:
        return ReviewState()

    if not reasons:
        # Quality-only failure: the job is publishable (apply path + deadline
        # present) so it stays live, but is queued for an admin content pass.
        return ReviewState(
            is_active=True,
            is_review_required=True,
            review_reason=quality[0],
            admin_review_reason=",".join(quality),
        )

    # Legacy reasons keep their exact review_reason encoding — admin presets
    # and auto-dismiss match on these values. Quality tokens ride along in
    # the admin_review_reason CSV.
    review_reason = "both" if len(reasons) == 2 else reasons[0]
    legacy = {
        "no_apply_path": "missing_apply_link,missing_contact",
        "no_deadline": "missing_deadline",
        "both": "missing_apply_link,missing_contact,missing_deadline",
    }[review_reason]
    admin_reason = ",".join([legacy, *quality]) if quality else legacy

    from app.services.job_publication import compute_contact_is_active

    is_active = compute_contact_is_active(
        apply_url=apply_url,
        apply_email=apply_email,
        contact_phone=contact_phone,
        admin_published=admin_published,
    )
    return ReviewState(
        is_active=is_active,
        is_review_required=True,
        review_reason=review_reason,
        admin_review_reason=admin_reason,
    )


def apply_review_state_to_row(row: dict[str, Any], state: ReviewState) -> dict[str, Any]:
    """Merge ReviewState into a jobs insert/update dict."""
    row["is_active"] = state.is_active
    row["is_review_required"] = state.is_review_required
    row["review_reason"] = state.review_reason
    row["admin_review_reason"] = state.admin_review_reason
    return row


def can_publish_after_admin_edit(
    apply_url: str | None,
    apply_email: str | None,
    closing_date: date | str | None,
    contact_phone: str | None = None,
) -> bool:
    """True when admin filled enough to clear review and go live."""
    return (
        _has_apply_path(apply_url, apply_email, contact_phone)
        and closing_date is not None
    )
