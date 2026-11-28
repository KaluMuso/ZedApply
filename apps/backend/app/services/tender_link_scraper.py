"""Fetching + PDF-link selection for the tender ingestion pipeline.

Split out of tender_ingestion.py. Responsibilities:
  - fetch source pages with browser-like headers (many .gov.zm sites 403 bare clients)
  - degrade to unverified TLS on cert failures (expired/self-signed gov certs)
  - fall back to Jina reader only when the direct fetch fails
  - select ONLY same-site, recent, tender-looking PDF links (a shared stale
    cross-domain link previously leaked into every source's results)
"""
from __future__ import annotations

import logging
import re
import ssl
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8",
}

TENDER_LINK_KEYWORDS = (
    "tender",
    "procurement",
    "bid",
    "rfq",
    "rfp",
    "eoi",
    "quotation",
    "invitation",
    "notice",
    "supply",
)

# Cap per-source PDF volume: each PDF costs a download + storage upload + LLM call.
MAX_PDF_LINKS_PER_SOURCE = 10

# Links whose newest embedded year is older than (current year - 1) are skipped.
STALE_YEARS_BACK = 1

# Digit boundaries: without them an ID like ?id=12019345 reads as year 2019
# and a live tender link gets silently dropped as stale.
_YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d)")
# Jina reader returns markdown links: [Text](https://.../doc.pdf)
_MD_PDF_LINK_RE = re.compile(r"\((https?://[^\s()]+?\.pdf[^\s()]*)\)", re.IGNORECASE)


def _is_cert_error(exc: BaseException) -> bool:
    if isinstance(exc, ssl.SSLCertVerificationError):
        return True
    return "CERTIFICATE_VERIFY_FAILED" in str(exc)


async def http_get(url: str, timeout: float) -> httpx.Response:
    """GET with browser headers; on cert-verification failure retry unverified.

    These are public tender notice pages on gov sites that frequently serve
    expired or self-signed certs — degrading beats skipping the source.
    """
    try:
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers=BROWSER_HEADERS
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp
    except Exception as exc:
        if not _is_cert_error(exc):
            raise
        logger.warning(
            "TLS verification failed for %s; retrying without certificate verification", url
        )
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers=BROWSER_HEADERS, verify=False
        ) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            return resp


def _same_site(link_url: str, source_url: str) -> bool:
    link_host = (urlparse(link_url).hostname or "").lower().removeprefix("www.")
    source_host = (urlparse(source_url).hostname or "").lower().removeprefix("www.")
    if not link_host or not source_host:
        return False
    return (
        link_host == source_host
        or link_host.endswith("." + source_host)
        or source_host.endswith("." + link_host)
    )


def _newest_year(link_url: str) -> int | None:
    years = [int(m.group(0)) for m in _YEAR_RE.finditer(link_url)]
    return max(years) if years else None


def _looks_stale(link_url: str, *, now_year: int | None = None) -> bool:
    newest = _newest_year(link_url)
    if newest is None:
        return False
    current = now_year if now_year is not None else datetime.now(timezone.utc).year
    return newest < current - STALE_YEARS_BACK


def select_pdf_links(html_text: str, source_url: str) -> list[str]:
    """Extract candidate PDF links, then keep same-site + recent, ranked by
    tender-keyword relevance and newest year, capped at MAX_PDF_LINKS_PER_SOURCE."""
    candidates: set[str] = set()

    soup = BeautifulSoup(html_text, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        lower = href.lower()
        if lower.endswith(".pdf") or (".pdf" in lower and "tender" in lower):
            candidates.add(urljoin(source_url, href))

    for md_link in _MD_PDF_LINK_RE.findall(html_text):
        candidates.add(urljoin(source_url, md_link))

    filtered = [
        link
        for link in candidates
        if _same_site(link, source_url) and not _looks_stale(link)
    ]
    dropped = len(candidates) - len(filtered)
    if dropped:
        logger.info(
            "Dropped %d off-site/stale PDF link(s) for %s", dropped, source_url
        )

    def _rank(link: str) -> tuple[int, int, str]:
        lower = link.lower()
        keyword_hit = any(k in lower for k in TENDER_LINK_KEYWORDS)
        return (0 if keyword_hit else 1, -(_newest_year(link) or 0), link)

    filtered.sort(key=_rank)
    return filtered[:MAX_PDF_LINKS_PER_SOURCE]


async def lenient_direct_fetch(url: str) -> str:
    """Last-resort direct GET (TLS verification stays ON) that tolerates
    non-2xx statuses: some sites serve the real listing with a 4xx/odd status
    to bot-ish clients. Returns "" when nothing usable came back; never raises.
    """
    try:
        async with httpx.AsyncClient(
            timeout=30.0, follow_redirects=True, headers=BROWSER_HEADERS
        ) as client:
            resp = await client.get(url)
        if resp.status_code < 500 and len(resp.text) > 500:
            return resp.text
    except Exception as exc:
        logger.warning("Lenient direct fetch failed for %s: %s", url, exc)
    return ""


async def fetch_source_html(url: str) -> tuple[str, str | None]:
    """Fetch a source page's HTML and return (html, fetch_error).

    Direct fetch with browser headers + TLS degrade; Jina reader fallback for
    fetch-hostile / JS-rendered pages. ``fetch_error`` is set only when the
    page could not be fetched at all. Shared by both the PDF-link path and the
    inline-HTML tender-extraction path so they read the page exactly once each.
    """
    html_text = ""
    direct_error: str | None = None
    try:
        resp = await http_get(url, timeout=30.0)
        html_text = resp.text
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            # Dead source URL — Jina cannot render a page that doesn't exist.
            # Surface it so admins fix the procurement_sources row.
            logger.warning("Source URL is dead (404): %s", url)
            return "", f"Source URL returned 404: {url}"
        direct_error = str(exc)
        logger.warning("Failed to fetch %s: %s", url, exc)
    except Exception as exc:
        direct_error = str(exc)
        logger.warning("Failed to fetch %s: %s", url, exc)

    if not html_text:
        logger.info("Direct fetch failed or empty for %s, falling back to Jina reader.", url)
        try:
            resp = await http_get(f"https://r.jina.ai/{url}", timeout=60.0)
            html_text = resp.text
        except Exception as exc:
            # Jina answers 422 (and other 4xx) for hosts it cannot render
            # (Sentry ZEDCV-BACKEND-4V). Never raise: try one lenient direct
            # fetch, and otherwise report a per-source error string.
            logger.warning("Jina fallback failed for %s: %s", url, exc)
            html_text = await lenient_direct_fetch(url)
            if not html_text:
                return "", (
                    f"Failed to fetch source HTML (direct: {direct_error or 'empty body'}; "
                    f"jina: {exc})"
                )

    if not html_text:
        return "", "Source page fetch returned an empty body"

    return html_text, None


async def fetch_pdf_links(url: str) -> tuple[list[str], str | None]:
    """Fetch the source page and return (pdf_links, fetch_error).

    fetch_error is set only when the page could not be fetched at all —
    callers must count it toward errors_count instead of silently yielding
    an empty result.
    """
    html_text, error = await fetch_source_html(url)
    if error:
        return [], error
    return select_pdf_links(html_text, url), None


async def download_pdf(url: str) -> bytes | None:
    """Download a PDF into memory. Returns None when unreachable or not a PDF."""
    try:
        resp = await http_get(url, timeout=60.0)
        if resp.content.startswith(b"%PDF-"):
            return resp.content
        logger.warning("URL %s did not return a PDF payload", url)
    except Exception as exc:
        logger.warning("Failed to download PDF from %s: %s", url, exc)
    return None
