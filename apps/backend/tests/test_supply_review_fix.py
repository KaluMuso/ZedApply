"""Supply/review-queue fixes: expired-at-intake, listing-page apply, promo links."""
import asyncio
import re
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bs4 import BeautifulSoup

from app.services.job_expiry import (
    build_expired_dismiss_patch,
    is_closing_date_past,
    parse_closing_date,
)
from app.services.listing_page_apply import (
    LISTING_PAGE_APPLY_SOURCE,
    apply_listing_page_fallback,
    is_promo_apply_url,
    listing_page_site,
)

TODAY = date.today()
PAST = (TODAY - timedelta(days=3)).isoformat()
FUTURE = (TODAY + timedelta(days=10)).isoformat()
GZ_URL = "https://www.gozambiajobs.com/jobs/804889726-operations-office-administrator"
LI_URL = "https://zm.linkedin.com/jobs/view/section-manager-at-lc-waikiki-448623"
LONG_DESC = "Responsible for running daily operations and reporting. " * 8


# ── job_expiry ────────────────────────────────────────────────────────────


def test_is_closing_date_past_semantics():
    assert is_closing_date_past(PAST)
    assert not is_closing_date_past(TODAY.isoformat())  # closes today = still open
    assert not is_closing_date_past(FUTURE)
    assert not is_closing_date_past(None)
    assert not is_closing_date_past("")
    assert not is_closing_date_past("garbage")
    assert is_closing_date_past(TODAY - timedelta(days=1))
    assert parse_closing_date(f"{FUTURE}T00:00:00Z") == TODAY + timedelta(days=10)


def test_expired_dismiss_patch_hides_and_leaves_queue():
    patch_ = build_expired_dismiss_patch()
    assert patch_["is_active"] is False
    assert patch_["is_review_required"] is False
    assert patch_["review_reason"] == "auto_dismissed_expired"
    assert patch_["admin_reviewed_at"]


# ── ingest (jobs.py, also used by WhatsApp) ───────────────────────────────


def test_ingest_rejects_already_expired_listing():
    from app.api.v1.jobs import _ingest_one_job
    from tests.test_track4b import MemorySupabase, _job

    supabase = MemorySupabase()
    job = _job(
        closing_date=PAST,
        apply_url="https://company.test/apply",
        apply_email="hr@test.com",
    )
    with patch(
        "app.api.v1.jobs.generate_embedding", new=AsyncMock(return_value=[0.1] * 768)
    ) as embed:
        status, detail = asyncio.run(_ingest_one_job(supabase, job, []))
    assert (status, detail) == ("skipped", "expired")
    assert supabase.rows("jobs") == []
    embed.assert_not_called()


def test_ingest_still_accepts_open_listing():
    from app.api.v1.jobs import _ingest_one_job
    from app.services.job_enricher import JobEnrichment
    from tests.test_track4b import MemorySupabase, _job

    supabase = MemorySupabase()
    job = _job(
        closing_date=FUTURE,
        apply_url="https://company.test/apply",
        apply_email="hr@test.com",
    )
    with patch(
        "app.api.v1.jobs.generate_embedding", new=AsyncMock(return_value=[0.1] * 768)
    ), patch(
        "app.api.v1.jobs.enrich_job", new=AsyncMock(return_value=JobEnrichment())
    ), patch("app.api.v1.jobs.apply_job_enrichment", new=AsyncMock()):
        status, _ = asyncio.run(_ingest_one_job(supabase, job, []))
    assert status == "ingested"


# ── target scraper ────────────────────────────────────────────────────────


def test_target_scraper_skips_expired_items_and_stores_deadline():
    from app.services import target_scraper

    inserted: list[dict] = []
    sb = MagicMock()

    def table(name):
        t = MagicMock()
        if name == "scrape_targets":
            t.select.return_value.eq.return_value.execute.return_value = MagicMock(
                data=[
                    {
                        "id": "t1",
                        "company_name": "Acme",
                        "url": "https://acme.test/careers",
                        "target_type": "jobs",
                        "last_scraped_at": None,
                    }
                ]
            )
        elif name == "jobs":
            t.select.return_value.eq.return_value.execute.return_value = MagicMock(data=[])
            t.select.return_value.eq.return_value.eq.return_value.execute.return_value = MagicMock(data=[])
            t.insert.side_effect = lambda row: (inserted.append(row), MagicMock())[1]
        return t

    sb.table.side_effect = table
    items = [
        {"title": "Old Role", "apply_url": "https://acme.test/j/1", "location": "", "description": "", "closing_date": PAST},
        {"title": "Open Role", "apply_url": "https://acme.test/j/2", "location": "", "description": "", "closing_date": FUTURE},
    ]
    with patch.object(
        target_scraper, "fetch_and_extract_jobs", new=AsyncMock(return_value=items)
    ), patch(
        "app.services.target_job_ingest.generate_embedding",
        new=AsyncMock(return_value=[0.0] * 768),
    ), patch(
        "app.services.deep_enrich.schedule_post_ingest_deep_enrich",
        new=AsyncMock(),
    ):
        asyncio.run(target_scraper.trigger_scrape_targets(sb))
    assert [r["title"] for r in inserted] == ["Open Role"]
    assert inserted[0]["closing_date"] == FUTURE


# ── listing-page apply ────────────────────────────────────────────────────


def test_listing_page_site_only_for_per_job_urls():
    assert listing_page_site(GZ_URL) == "GoZambiaJobs"
    assert listing_page_site(LI_URL) == "LinkedIn"
    assert listing_page_site("https://www.gozambiajobs.com/") is None
    assert listing_page_site("https://www.gozambiajobs.com/jobs") is None
    assert listing_page_site("https://www.linkedin.com/company/acme") is None
    assert listing_page_site("https://jobwebzambia.com/jobs/1-x") is None


@pytest.mark.parametrize(
    "url",
    [
        "https://myairtelapp.onelink.me/Dldp/8cqjjdi7",
        "https://www.airtelmoney.co.zm/?utm_source=gozambiajobs",
        "https://gotanzaniajobs.com/",
        "https://ourwords.africa/?source=gozambiajobs.com",
    ],
)
def test_promo_urls_detected_and_never_sanitized_through(url):
    from app.services.job_quality import sanitize_apply_url

    assert is_promo_apply_url(url)
    assert sanitize_apply_url(url) is None


def test_real_employer_urls_not_promo():
    assert not is_promo_apply_url("https://zoologisch.jobs.personio.de/job/1")
    assert not is_promo_apply_url("https://www.gozambiajobs.com/jobs/1-x")


def test_fallback_sets_listing_url_and_clears_pending_enrich():
    row = {
        "source_url": GZ_URL,
        "apply_url": None,
        "apply_email": None,
        "contact_phone": None,
        "deactivation_reason": "no_valid_apply_path_pending_enrich",
    }
    assert apply_listing_page_fallback(row)
    assert row["apply_url"] == GZ_URL
    assert row["apply_source"] == LISTING_PAGE_APPLY_SOURCE
    assert row["deactivation_reason"] is None


def test_fallback_replaces_promo_but_never_real_contacts():
    promo = {"source_url": GZ_URL, "apply_url": "https://myairtelapp.onelink.me/x"}
    assert apply_listing_page_fallback(promo) and promo["apply_url"] == GZ_URL
    for keep in (
        {"source_url": GZ_URL, "apply_email": "hr@employer.co.zm"},
        {"source_url": GZ_URL, "contact_phone": "+260971234567"},
        {"source_url": GZ_URL, "apply_url": "https://employer.example/apply"},
        {"source_url": "https://jobwebzambia.com/jobs/1-x"},
        {"source_url": "https://www.gozambiajobs.com/"},
        {"source_url": None},
    ):
        before = dict(keep)
        assert not apply_listing_page_fallback(keep)
        assert keep == before


def test_has_valid_apply_path_accepts_listing_page_source_only():
    from app.services.job_quality import has_valid_apply_path

    assert has_valid_apply_path({"apply_url": GZ_URL}) == (False, "aggregator_only_no_contact")
    assert has_valid_apply_path({"apply_url": GZ_URL, "apply_source": "listing_page"})[0]
    assert has_valid_apply_path({"apply_url": LI_URL})[0]


def test_listing_page_job_passes_compute_review_state():
    from app.services.job_activation import compute_review_state

    state = compute_review_state(
        apply_url=GZ_URL,
        apply_email=None,
        closing_date=FUTURE,
        description=LONG_DESC,
        skills_count=5,
        title="Operations Administrator",
    )
    assert not state.is_review_required and state.is_active


# ── deep_link_jobs integration ────────────────────────────────────────────


def _enrich(row, result):
    from app.services.deep_link_jobs import enrich_job_row

    fake = MagicMock()
    table = MagicMock()
    fake.table.return_value = table
    table.update.return_value.eq.return_value.execute.return_value = MagicMock(data=[{"id": "j1"}])
    with patch(
        "app.services.deep_link_enricher.enrich_from_source_url",
        new_callable=AsyncMock,
        return_value=result,
    ):
        asyncio.run(enrich_job_row(fake, "j1", row))
    return table.update.call_args[0][0]


def _row(source_url, **kw):
    base = {
        "apply_url": None,
        "apply_email": None,
        "contact_phone": None,
        "source_url": source_url,
        "enrichment_attempted_at": None,
        "closing_date": FUTURE,
        "is_review_required": False,
        "is_active": False,
        "deactivation_reason": "no_valid_apply_path_pending_enrich",
        "description": LONG_DESC,
    }
    base.update(kw)
    return base


@pytest.mark.parametrize("url", [LI_URL, GZ_URL])
def test_enrichment_miss_falls_back_to_listing_page(url):
    from app.services.deep_link_parsers import EnrichmentResult

    body = _enrich(_row(url), EnrichmentResult(parser="x"))
    assert body["apply_url"] == url
    assert body["apply_source"] == "listing_page"
    assert body["is_active"] is True
    assert body["is_review_required"] is False
    assert body["review_reason"] is None
    assert body["deactivation_reason"] is None


def test_enrichment_hit_still_beats_listing_page():
    from app.services.deep_link_parsers import EnrichmentResult

    body = _enrich(
        _row(GZ_URL),
        EnrichmentResult(apply_email="jobs@employer.example", apply_source="enriched"),
    )
    assert body["apply_email"] == "jobs@employer.example"
    assert body.get("apply_source") == "enriched"
    assert body.get("apply_url") is None


def test_non_listing_board_still_goes_to_review_without_apply_path():
    from app.services.deep_link_parsers import EnrichmentResult

    body = _enrich(_row("https://jobwebzambia.com/jobs/1-x"), EnrichmentResult(parser="x"))
    assert "apply_url" not in body
    assert body["is_review_required"] is True
    assert body["review_reason"] == "no_apply_path"


def test_enrichment_dismisses_job_found_to_be_expired():
    from app.services.deep_link_parsers import EnrichmentResult

    body = _enrich(
        _row(GZ_URL, closing_date=PAST),
        EnrichmentResult(apply_email="jobs@employer.example", apply_source="enriched"),
    )
    assert body["is_active"] is False
    assert body["is_review_required"] is False
    assert body["review_reason"] == "auto_dismissed_expired"
