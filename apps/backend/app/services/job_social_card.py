"""Job → branded social card orchestration.

Bridges job rows and the local card renderer: builds the renderer field
dict (including the QR deep-link), reuses a previously rendered card via
``jobs.social_card_url`` (migration 176), and best-effort persists fresh
renders back to the row so the frontend can serve the SAME card as the
og:image on /jobs/{id} — WhatsApp/Facebook link previews then show the
branded design instead of the generic OG fallback.

Used by channel_publisher (posting) and available to any future cron that
needs a card URL without re-rendering.
"""
from __future__ import annotations

import logging
from typing import Any

from supabase import Client

from app.core.config import get_settings
from app.services.job_card_renderer import render_job_card_local

logger = logging.getLogger(__name__)


def format_kwacha(ngwee: int | None) -> str:
    """Ngwee → display Kwacha ("K18,000"); empty string for missing values."""
    if not ngwee:
        return ""
    return f"K{ngwee // 100:,}"


def job_page_url(job_id: str) -> str:
    base = get_settings().app_url.rstrip("/")
    return f"{base}/jobs/{job_id}"


def format_salary_range(job: dict[str, Any]) -> str:
    """"K18,000 – K25,000" from the job's ngwee salary_min/salary_max."""
    bits = [
        format_kwacha(int(job[k]))
        for k in ("salary_min", "salary_max")
        if job.get(k)
    ]
    return " – ".join(bits)


def build_job_card_fields(job: dict[str, Any]) -> dict[str, str]:
    """Renderer field dict for a jobs row (standard new-job card)."""
    job_id = str(job.get("id") or "")
    return {
        "title": str(job.get("title") or ""),
        "company": str(job.get("company") or ""),
        "salary": format_salary_range(job),
        "location": str(job.get("location") or ""),
        "deadline": str(job.get("closing_date") or ""),
        "category": "New Job",
        "qr_url": job_page_url(job_id) if job_id else "",
        # Drives the "ZAQA required" ribbon on the branded card.
        "requires_zaqa": "true" if job.get("requires_zaqa") else "",
    }


async def get_or_render_job_card(
    supabase: Client, job: dict[str, Any]
) -> str | None:
    """Return the job's branded card URL, rendering + persisting on a miss.

    Reuses ``jobs.social_card_url`` when already set (no re-render or
    re-upload). A fresh render is written back to the row best-effort —
    persistence failure only logs; the caller still gets the URL. Returns
    None when the render itself fails (callers post text-only).
    """
    existing = str(job.get("social_card_url") or "").strip()
    if existing:
        return existing

    job_id = str(job.get("id") or "")
    try:
        card = await render_job_card_local(
            build_job_card_fields(job), supabase, slug=job_id or "card"
        )
    except Exception:
        logger.warning("job card render failed job=%s", job_id, exc_info=True)
        return None

    url = card.get("design_url")
    if url and job_id:
        try:
            supabase.table("jobs").update({"social_card_url": url}).eq(
                "id", job_id
            ).execute()
        except Exception:
            logger.warning(
                "social_card_url persist failed job=%s", job_id, exc_info=True
            )
    return url
