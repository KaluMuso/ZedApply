"""Quality path for jobs discovered by scrape targets (careers pages).

Target-scraped jobs used to be inserted ``is_active=false`` +
``is_review_required=true`` with no apply URL or deadline, so none of them ever
reached the public feed. They now follow the same path as board jobs
(``ingest_one_job``):

1. already-closed listings are dropped at intake;
2. the careers-page listing link is the apply path (``apply_source =
   'source_fallback'``) unless it is an aggregator/promo link;
3. a missing deadline gets the same default as board ingest;
4. ``apply_ingest_quality_to_job_data`` + ``compute_review_state`` decide
   ``is_active`` / ``is_review_required``;
5. the caller then runs the post-ingest deep-enrich tick, which fetches the
   listing page and fills the real apply URL / email / closing date.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from app.services.deep_link_parsers.base import sanitize_listing_source_url
from app.services.embedding import generate_embedding
from app.services.embedding_inputs import build_job_embedding_text, job_task_type
from app.services.job_activation import (
    apply_review_state_to_row,
    compute_review_state,
    instructions_text_has_contact,
)
from app.services.job_expiry import parse_closing_date
from app.services.job_publication import apply_contact_activation
from app.services.job_quality import (
    _apply_url_is_real,
    apply_ingest_quality_to_job_data,
)
from app.services.listing_page_apply import is_promo_apply_url

logger = logging.getLogger(__name__)

# Same default as app.api.v1.jobs._DEFAULT_DEADLINE_DAYS (PR #314).
DEFAULT_DEADLINE_DAYS = 14

SKIP_EXPIRED = "expired"


def build_target_job_row(
    *,
    target_id: str | None,
    company_name: str,
    title: str,
    listing_url: str,
    item: dict[str, Any],
    today: date | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Return ``(row, None)`` to insert, or ``(None, skip_reason)``."""
    today = today or date.today()
    closing = parse_closing_date(item.get("closing_date"))
    if closing is not None and closing < today:
        return None, SKIP_EXPIRED

    row: dict[str, Any] = {
        "title": title.strip()[:500],
        "company": company_name,
        "location": (item.get("location") or "").strip() or None,
        "description": (item.get("description") or "").strip() or None,
        "source": "scraper",
        "source_url": sanitize_listing_source_url(listing_url) or listing_url,
        "closing_date": (
            closing if closing is not None else today + timedelta(days=DEFAULT_DEADLINE_DAYS)
        ).isoformat(),
    }
    if target_id:
        row["scrape_target_id"] = target_id

    listing = row["source_url"]
    if (
        listing
        and listing.lower().startswith(("http://", "https://"))
        and not is_promo_apply_url(listing)
        and _apply_url_is_real(listing)
    ):
        row["apply_url"] = listing
        row["apply_source"] = "source_fallback"

    apply_ingest_quality_to_job_data(row, original_contact_phone=None)
    review = compute_review_state(
        apply_url=row.get("apply_url"),
        apply_email=row.get("apply_email"),
        contact_phone=row.get("contact_phone"),
        closing_date=row.get("closing_date"),
        application_instructions=None,
        instructions_have_contact=instructions_text_has_contact(None),
        description=row.get("description"),
        title=row.get("title"),
    )
    apply_review_state_to_row(row, review)
    apply_contact_activation(row)
    if row.get("deactivation_reason"):
        row["is_active"] = False
    return row, None


async def attach_embedding(row: dict[str, Any]) -> None:
    """Best-effort embedding (deep-enrich regenerates it after enrichment)."""
    try:
        row["embedding"] = await generate_embedding(
            build_job_embedding_text(
                title=row["title"],
                company=row.get("company"),
                description=row.get("description"),
            ),
            task_type=job_task_type(),
        )
    except Exception as exc:
        logger.warning("target job embedding failed title=%r: %s", row.get("title"), exc)


def job_exists(supabase: Any, *, title: str, company_name: str, listing_url: str) -> bool:
    if (
        supabase.table("jobs").select("id").eq("source_url", listing_url).execute().data
    ):
        return True
    return bool(
        supabase.table("jobs")
        .select("id")
        .eq("title", title)
        .eq("company", company_name)
        .execute()
        .data
    )


def insert_target_job(supabase: Any, row: dict[str, Any]) -> bool:
    """Insert; a dedupe-key collision counts as 'not new' rather than an error."""
    try:
        supabase.table("jobs").insert(row).execute()
    except Exception as exc:
        msg = str(exc).lower()
        if "duplicate key" in msg or "idx_jobs_dedupe_key_active" in msg:
            return False
        raise
    return True


async def ingest_target_job(
    supabase: Any,
    *,
    target_id: str | None,
    company_name: str,
    title: str,
    listing_url: str,
    item: dict[str, Any],
) -> str:
    """Full path for one item. Returns 'inserted', 'duplicate' or 'expired'."""
    row, skip = build_target_job_row(
        target_id=target_id,
        company_name=company_name,
        title=title,
        listing_url=listing_url,
        item=item,
    )
    if row is None:
        return skip or "skipped"
    if job_exists(
        supabase, title=row["title"], company_name=company_name, listing_url=row["source_url"]
    ):
        return "duplicate"
    await attach_embedding(row)
    return "inserted" if insert_target_job(supabase, row) else "duplicate"
