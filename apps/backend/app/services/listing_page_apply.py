"""Boards where applying happens on the listing page itself.

LinkedIn ("Easy Apply" / Apply button) and GoZambiaJobs ("Apply for this job"
-> /jobs/<id>/apply) never expose a separate employer URL or email for many
listings. After enrichment has had its chance, the canonical listing URL *is*
the apply path, recorded with ``apply_source='listing_page'`` (migration 195).
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

LISTING_PAGE_APPLY_SOURCE = "listing_page"

# host suffix -> button label suffix. Extend here for similar boards.
LISTING_PAGE_APPLY_HOSTS: dict[str, str] = {
    "linkedin.com": "LinkedIn",
    "gozambiajobs.com": "GoZambiaJobs",
}

_LINKEDIN_JOB_PATH_RE = re.compile(r"^/(?:comm/)?jobs/view/", re.IGNORECASE)
_GOZAMBIA_JOB_PATH_RE = re.compile(r"^/jobs/\d+", re.IGNORECASE)

# Promo / sister-site links boards stamp on every listing. They are never an
# employer apply route (GoZambiaJobs pages carry Airtel Money ads, which the
# parsers used to save as apply_url on ~75% of live GoZambiaJobs jobs).
PROMO_HOST_FRAGMENTS: tuple[str, ...] = (
    "onelink.me",
    "airtelmoney.co.zm",
    "ourwords.africa",
)
_SISTER_BOARD_HOST_RE = re.compile(r"(^|\.)go(?!zambia)[a-z]+jobs\.com$", re.IGNORECASE)


def _host(url: str | None) -> str:
    host = (urlparse((url or "").strip()).netloc or "").lower()
    return host[4:] if host.startswith("www.") else host


def is_promo_apply_url(url: str | None) -> bool:
    """True for ad/sister-site links that must never be saved as apply_url."""
    host = _host(url)
    if not host:
        return False
    if any(frag in host for frag in PROMO_HOST_FRAGMENTS):
        return True
    return bool(_SISTER_BOARD_HOST_RE.search(host))


def listing_page_site(url: str | None) -> str | None:
    """Board label (e.g. ``LinkedIn``) when ``url`` is a per-job listing page."""
    raw = (url or "").strip()
    if not raw.lower().startswith(("http://", "https://")):
        return None
    parsed = urlparse(raw)
    host = _host(raw)
    for suffix, label in LISTING_PAGE_APPLY_HOSTS.items():
        if host == suffix or host.endswith("." + suffix):
            if suffix == "linkedin.com":
                ok = bool(_LINKEDIN_JOB_PATH_RE.match(parsed.path or ""))
            else:
                ok = bool(_GOZAMBIA_JOB_PATH_RE.match(parsed.path or ""))
            return label if ok else None
    return None


def is_listing_page_apply_url(url: str | None) -> bool:
    return listing_page_site(url) is not None


def _blank(value: Any) -> bool:
    return not (value and str(value).strip())


def apply_listing_page_fallback(row: dict[str, Any]) -> bool:
    """Use the listing URL as the apply path when nothing better exists.

    Mutates ``row`` (apply_url, apply_source, clears apply-path deactivation)
    and returns True when applied. Callers must only invoke this once
    enrichment has been attempted, so employer emails/URLs still win.
    """
    if not (_blank(row.get("apply_email")) and _blank(row.get("contact_phone"))):
        return False
    current = row.get("apply_url")
    if not _blank(current) and not is_promo_apply_url(current):
        return False
    source_url = str(row.get("source_url") or "").strip()
    if not is_listing_page_apply_url(source_url):
        return False
    row["apply_url"] = source_url
    row["apply_source"] = LISTING_PAGE_APPLY_SOURCE
    from app.services.job_quality import APPLY_PATH_DEACTIVATION_REASONS

    if str(row.get("deactivation_reason") or "") in APPLY_PATH_DEACTIVATION_REASONS:
        row["deactivation_reason"] = None
    return True
