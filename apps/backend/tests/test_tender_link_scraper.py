"""Tests for tender_link_scraper: same-site scoping, staleness, ranking, errors."""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.tender_link_scraper import (
    MAX_PDF_LINKS_PER_SOURCE,
    _looks_stale,
    _same_site,
    fetch_pdf_links,
    select_pdf_links,
)

CURRENT_YEAR = datetime.now(timezone.utc).year
SOURCE = "https://www.moh.gov.zm/tenders/"


# ── _same_site ──────────────────────────────────────────────────────────


def test_same_site_exact_and_www():
    assert _same_site("https://moh.gov.zm/a.pdf", "https://www.moh.gov.zm/tenders")
    assert _same_site("https://www.moh.gov.zm/a.pdf", "https://moh.gov.zm/tenders")


def test_same_site_subdomain():
    assert _same_site("https://docs.moh.gov.zm/a.pdf", "https://moh.gov.zm/tenders")


def test_same_site_rejects_sibling_gov_domain():
    # The bug: a zamstats.gov.zm link leaked into every source's results.
    assert not _same_site(
        "https://www.zamstats.gov.zm/phocadownload/Monthly/2021/x.pdf",
        "https://www.moh.gov.zm/tenders",
    )


# ── _looks_stale ────────────────────────────────────────────────────────


def test_stale_old_year():
    assert _looks_stale("https://x.gov.zm/2021/report.pdf", now_year=CURRENT_YEAR)


def test_not_stale_year_digits_inside_longer_id():
    # ?id=12019345 contains '2019' as a substring but is NOT a year marker.
    assert not _looks_stale(
        "https://x.gov.zm/download/file.php?id=12019345", now_year=CURRENT_YEAR
    )


def test_not_stale_recent_or_no_year():
    assert not _looks_stale(f"https://x.gov.zm/{CURRENT_YEAR}/t.pdf", now_year=CURRENT_YEAR)
    assert not _looks_stale(f"https://x.gov.zm/{CURRENT_YEAR - 1}/t.pdf", now_year=CURRENT_YEAR)
    assert not _looks_stale("https://x.gov.zm/tender-notice.pdf", now_year=CURRENT_YEAR)


# ── select_pdf_links ────────────────────────────────────────────────────


def test_select_scopes_to_same_site_and_recency():
    html = f"""
    <html><body>
      <a href="/downloads/tender-invitation-{CURRENT_YEAR}.pdf">Tender</a>
      <a href="https://www.zamstats.gov.zm/phocadownload/Monthly/2021/Vol 223.pdf">Stats</a>
      <a href="/archive/2019/old-tender.pdf">Old</a>
      <a href="/about.html">About</a>
    </body></html>
    """
    links = select_pdf_links(html, SOURCE)
    assert links == [f"https://www.moh.gov.zm/downloads/tender-invitation-{CURRENT_YEAR}.pdf"]


def test_select_parses_jina_markdown_links():
    md = f"[Tender Notice](https://www.moh.gov.zm/files/procurement-{CURRENT_YEAR}.pdf) and [Off-site](https://elsewhere.org/tender.pdf)"
    links = select_pdf_links(md, SOURCE)
    assert links == [f"https://www.moh.gov.zm/files/procurement-{CURRENT_YEAR}.pdf"]


def test_select_ranks_keywords_first_and_caps():
    anchors = "".join(
        f'<a href="/files/report-{i}.pdf">r</a>' for i in range(MAX_PDF_LINKS_PER_SOURCE + 5)
    )
    anchors += '<a href="/files/tender-notice.pdf">t</a>'
    links = select_pdf_links(f"<html><body>{anchors}</body></html>", SOURCE)
    assert len(links) == MAX_PDF_LINKS_PER_SOURCE
    assert links[0] == "https://www.moh.gov.zm/files/tender-notice.pdf"


# ── fetch_pdf_links error surfacing ─────────────────────────────────────


@pytest.mark.asyncio
async def test_fetch_pdf_links_404_skips_jina_and_reports_error():
    import httpx

    resp = MagicMock(status_code=404)
    exc = httpx.HTTPStatusError("404", request=MagicMock(), response=resp)
    with patch(
        "app.services.tender_link_scraper.http_get",
        new_callable=AsyncMock,
        side_effect=exc,
    ) as mock_get:
        links, error = await fetch_pdf_links(SOURCE)
    assert links == []
    assert error is not None and "404" in error
    mock_get.assert_awaited_once()  # no pointless Jina attempt on a dead URL


@pytest.mark.asyncio
async def test_fetch_pdf_links_reports_total_failure():
    with patch(
        "app.services.tender_link_scraper.http_get",
        new_callable=AsyncMock,
        side_effect=Exception("connection refused"),
    ):
        links, error = await fetch_pdf_links(SOURCE)
    assert links == []
    assert error is not None and "connection refused" in error


@pytest.mark.asyncio
async def test_fetch_pdf_links_success_returns_no_error():
    resp = MagicMock()
    resp.text = f'<a href="/tender-{CURRENT_YEAR}.pdf">t</a>'
    with patch(
        "app.services.tender_link_scraper.http_get",
        new_callable=AsyncMock,
        return_value=resp,
    ):
        links, error = await fetch_pdf_links(SOURCE)
    assert error is None
    assert links == [f"https://www.moh.gov.zm/tender-{CURRENT_YEAR}.pdf"]


@pytest.mark.asyncio
async def test_fetch_pdf_links_uses_jina_fallback():
    calls: list[str] = []

    async def _fake_get(url: str, timeout: float):
        calls.append(url)
        if url.startswith("https://r.jina.ai/"):
            resp = MagicMock()
            resp.text = f"[T](https://www.moh.gov.zm/tender-{CURRENT_YEAR}.pdf)"
            return resp
        raise Exception("403 Forbidden")

    with patch("app.services.tender_link_scraper.http_get", side_effect=_fake_get):
        links, error = await fetch_pdf_links(SOURCE)

    assert error is None
    assert links == [f"https://www.moh.gov.zm/tender-{CURRENT_YEAR}.pdf"]
    assert calls == [SOURCE, f"https://r.jina.ai/{SOURCE}"]


# ── pipeline wiring ──────────────────────────────────────────────────────────


def test_tender_ingestion_uses_link_scraper_functions():
    """Regression: stale local defs in tender_ingestion once shadowed these
    imports, so every pipeline run crashed unpacking the old single-value
    return. The pipeline module must re-export the link_scraper callables."""
    from app.services import tender_ingestion, tender_link_scraper

    assert tender_ingestion.fetch_pdf_links is tender_link_scraper.fetch_pdf_links
    assert tender_ingestion.download_pdf is tender_link_scraper.download_pdf
