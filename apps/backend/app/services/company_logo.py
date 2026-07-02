"""Resolve public logo URLs for company profiles."""
from __future__ import annotations

import logging
from urllib.parse import urlparse

from supabase import Client

logger = logging.getLogger(__name__)

_COMPANY_LOGOS_BUCKET = "company-logos"
_FAVICON_SZ = 128


def favicon_fallback_url(website: str | None) -> str | None:
    """Best-effort logo from the company website via Google's favicon service."""
    if not website or not str(website).strip():
        return None
    raw = str(website).strip()
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"
    host = urlparse(raw).hostname
    if not host:
        return None
    return f"https://www.google.com/s2/favicons?domain={host}&sz={_FAVICON_SZ}"


def resolve_company_logo_url(
    *,
    logo_storage_path: str | None,
    website: str | None,
    supabase: Client | None = None,
) -> str | None:
    """Return a browser-ready logo URL for CompanyPublic.logo_url.

    Priority:
      1. Absolute URL already stored in logo_storage_path
      2. Supabase public URL for a bucket object path
      3. Website favicon fallback (no DB write — cheap and always fresh)
    """
    path = (logo_storage_path or "").strip()
    if path:
        if path.startswith(("http://", "https://")):
            return path
        if supabase is not None:
            try:
                return supabase.storage.from_(_COMPANY_LOGOS_BUCKET).get_public_url(path)
            except Exception as e:
                logger.warning("get_public_url failed for company logo %r, using favicon fallback: %s", path, e)
    return favicon_fallback_url(website)
