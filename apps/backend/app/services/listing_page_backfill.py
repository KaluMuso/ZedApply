"""Re-evaluate LinkedIn / GoZambiaJobs jobs stuck without an apply path.

Pure decision logic (no I/O) used by ``scripts/republish_listing_page_jobs.py``
so it can be unit-tested. A row is only published when it passes the same
``compute_review_state`` checks ingest uses once the listing page is its apply
path.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from app.services.job_activation import compute_review_state
from app.services.job_expiry import is_closing_date_past
from app.services.job_quality import APPLY_PATH_DEACTIVATION_REASONS
from app.services.listing_page_apply import (
    apply_listing_page_fallback,
    is_promo_apply_url,
    listing_page_site,
)

SKIP_REVIEW_REASONS = frozenset({"duplicate", "permanently_inactive"})

SELECT_COLUMNS = (
    "id, title, description, source_url, apply_url, apply_email, contact_phone, "
    "apply_source, closing_date, application_instructions, is_active, "
    "is_review_required, review_reason, admin_reviewed_at, deactivation_reason, "
    "enrichment_attempted_at, deep_enriched_at, created_at"
)


@dataclass(frozen=True)
class Decision:
    action: str  # "publish" | "fix_promo_url" | "skip"
    reason: str
    site: str | None = None
    patch: dict[str, Any] | None = None


def _blank(value: Any) -> bool:
    return not (value and str(value).strip())


def evaluate_row(
    row: dict[str, Any],
    skills_count: int,
    *,
    today: date | None = None,
    now: datetime | None = None,
) -> Decision:
    site = listing_page_site(row.get("source_url"))
    if site is None:
        return Decision("skip", "not_listing_page_board")
    deact = str(row.get("deactivation_reason") or "")
    if deact.startswith("split") or deact == "expired_at_intake":
        return Decision("skip", deact or "split", site)
    if str(row.get("review_reason") or "") in SKIP_REVIEW_REASONS:
        return Decision("skip", f"review_reason_{row.get('review_reason')}", site)
    if is_closing_date_past(row.get("closing_date"), today=today):
        return Decision("skip", "expired", site)

    has_real_url = not _blank(row.get("apply_url")) and not is_promo_apply_url(
        row.get("apply_url")
    )
    if has_real_url or not _blank(row.get("apply_email")) or not _blank(
        row.get("contact_phone")
    ):
        return Decision("skip", "has_apply_path", site)
    if not (row.get("enrichment_attempted_at") or row.get("deep_enriched_at")):
        return Decision("skip", "enrichment_not_attempted", site)
    if deact and deact not in APPLY_PATH_DEACTIVATION_REASONS:
        return Decision("skip", "other_deactivation_reason", site)

    working = dict(row)
    if not apply_listing_page_fallback(working):
        return Decision("skip", "fallback_not_applicable", site)
    stamp = (now or datetime.now(timezone.utc)).isoformat()

    if row.get("is_active") is True:
        # Already live but carrying an ad link (Airtel promo etc.) as apply_url.
        return Decision(
            "fix_promo_url",
            "promo_apply_url_replaced",
            site,
            {
                "apply_url": working["apply_url"],
                "apply_source": working["apply_source"],
                "updated_at": stamp,
            },
        )

    state = compute_review_state(
        apply_url=working.get("apply_url"),
        apply_email=None,
        contact_phone=None,
        closing_date=working.get("closing_date"),
        application_instructions=working.get("application_instructions"),
        description=working.get("description") or "",
        skills_count=skills_count,
        title=working.get("title"),
    )
    if state.is_review_required:
        return Decision("skip", f"still_fails:{state.review_reason}", site)
    return Decision(
        "publish",
        "now_passes_review_checks",
        site,
        {
            "apply_url": working["apply_url"],
            "apply_source": working["apply_source"],
            "deactivation_reason": None,
            "is_active": True,
            "is_review_required": False,
            "review_reason": None,
            "admin_review_reason": None,
            "updated_at": stamp,
        },
    )
