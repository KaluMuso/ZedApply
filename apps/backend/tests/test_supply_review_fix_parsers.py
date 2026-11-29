"""Parsers, deep_enrich and backfill logic for the listing-page apply fix."""
import asyncio
import re
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from bs4 import BeautifulSoup

TODAY = date.today()
PAST = (TODAY - timedelta(days=3)).isoformat()
FUTURE = (TODAY + timedelta(days=10)).isoformat()
GZ_URL = "https://www.gozambiajobs.com/jobs/804889726-operations-office-administrator"
LONG_DESC = "Responsible for running daily operations and reporting. " * 8


# ── parsers ───────────────────────────────────────────────────────────────


def _cf(addr: str, key: int = 0x4F) -> str:
    return f"{key:02x}" + "".join(f"{b ^ key:02x}" for b in addr.encode())


GZ_HTML = """
<html><body>
<table class="job-info"><tr><th>How to apply</th><td>
  Email your CV to <a class="__cf_email__" data-cfemail="{cf}">[email&#160;protected]</a>
  <a href="https://myairtelapp.onelink.me/Dldp/8cqjjdi7">Download Airtel Money</a>
</td></tr></table>
<a href="/jobs/804889726/apply">Apply for this job</a>
<a href="https://myairtelapp.onelink.me/Dldp/8cqjjdi7"> </a>
</body></html>
"""


def test_cloudflare_obfuscated_email_is_decoded():
    from app.services.deep_link_parsers.base import cloudflare_protected_emails

    soup = BeautifulSoup(GZ_HTML.format(cf=_cf("hr@pulsarox.com")), "html.parser")
    assert cloudflare_protected_emails(soup) == ["hr@pulsarox.com"]


def test_gozambia_parser_returns_email_and_never_promo_link():
    from app.services.deep_link_parsers.gozambiajobs import parse

    contact = parse(GZ_HTML.format(cf=_cf("hr@pulsarox.com")), GZ_URL)
    assert contact.apply_email == "hr@pulsarox.com"
    assert contact.apply_url is None


def test_gozambia_parser_promo_only_page_yields_no_apply_url():
    from app.services.deep_link_parsers.gozambiajobs import parse

    html = '<a href="https://myairtelapp.onelink.me/x">Apply now with Airtel</a>'
    contact = parse(html, GZ_URL)
    assert contact.apply_url is None and contact.apply_email is None


def test_description_url_extractor_skips_promo_hosts():
    from app.services.description_body_extractor import extract_apply_from_description

    result = extract_apply_from_description(
        "Get the app at https://myairtelapp.onelink.me/Dldp/8cqjjdi7 today"
    )
    assert result.apply_url is None


# ── deep_enrich ───────────────────────────────────────────────────────────


def test_deep_enrich_patch_uses_listing_page_when_page_has_no_contact():
    from app.services.deep_enrich import DeepEnrichRole, _role_to_job_patch

    role = DeepEnrichRole(
        title="Operations Administrator",
        company="Pulsar",
        description_md=LONG_DESC,
        skills_required=["operations", "reporting", "excel"],
        closing_date=TODAY + timedelta(days=9),
    )
    parent = {"source_url": GZ_URL, "company": "Pulsar", "source": "scraper"}
    patch_ = _role_to_job_patch(role, parent)
    assert patch_["apply_url"] == GZ_URL
    assert patch_["apply_source"] == "listing_page"
    assert patch_["is_review_required"] is False
    assert patch_["is_active"] is True


def test_deep_enrich_skips_expired_children():
    from app.services.deep_enrich import DeepEnrichRole, _insert_child_job

    role = DeepEnrichRole(
        title="Driver",
        description_md=LONG_DESC,
        closing_date=TODAY - timedelta(days=28),
    )
    sb = MagicMock()
    child = asyncio.run(
        _insert_child_job(sb, {"source_url": GZ_URL}, role, parent_sig="sig")
    )
    assert child is None
    sb.table.assert_not_called()


# ── backfill script logic ─────────────────────────────────────────────────


def _bf_row(**kw):
    row = {
        "id": "j1",
        "title": "Operations Administrator",
        "description": LONG_DESC,
        "source_url": GZ_URL,
        "apply_url": None,
        "apply_email": None,
        "contact_phone": None,
        "closing_date": FUTURE,
        "is_active": False,
        "is_review_required": False,
        "review_reason": "auto_dismissed_hidden",
        "deactivation_reason": "no_valid_apply_path_pending_enrich",
        "enrichment_attempted_at": "2026-11-20T00:00:00+00:00",
        "deep_enriched_at": None,
    }
    row.update(kw)
    return row


def test_backfill_publishes_row_that_passes_checks():
    from app.services.listing_page_backfill import evaluate_row

    d = evaluate_row(_bf_row(), skills_count=5)
    assert d.action == "publish"
    assert d.patch["apply_url"] == GZ_URL
    assert d.patch["apply_source"] == "listing_page"
    assert d.patch["is_active"] is True and d.patch["is_review_required"] is False


@pytest.mark.parametrize(
    ("overrides", "skills", "reason"),
    [
        ({"closing_date": PAST}, 5, "expired"),
        ({"description": "short"}, 5, "still_fails:thin_content"),
        ({}, 1, "still_fails:insufficient_skills"),
        ({"title": "Tender for Construction of a Classroom Block"}, 5, "still_fails:tender_notice"),
        ({"closing_date": None}, 5, "still_fails:no_deadline"),
        ({"enrichment_attempted_at": None}, 5, "enrichment_not_attempted"),
        ({"deactivation_reason": "split_into_children"}, 5, "split_into_children"),
        ({"review_reason": "permanently_inactive"}, 5, "review_reason_permanently_inactive"),
        ({"apply_email": "hr@employer.co.zm"}, 5, "has_apply_path"),
        ({"source_url": "https://jobwebzambia.com/jobs/1-x"}, 5, "not_listing_page_board"),
        ({"deactivation_reason": "thin_description"}, 5, "other_deactivation_reason"),
    ],
)
def test_backfill_skips_unsafe_rows(overrides, skills, reason):
    from app.services.listing_page_backfill import evaluate_row

    d = evaluate_row(_bf_row(**overrides), skills_count=skills)
    assert d.action == "skip"
    assert d.reason.startswith(reason), d.reason
    assert d.patch is None


def test_backfill_fixes_live_row_with_promo_apply_url_without_changing_state():
    from app.services.listing_page_backfill import evaluate_row

    d = evaluate_row(
        _bf_row(
            is_active=True,
            deactivation_reason=None,
            review_reason=None,
            apply_url="https://myairtelapp.onelink.me/Dldp/8cqjjdi7",
            apply_source="enriched",
        ),
        skills_count=0,
    )
    assert d.action == "fix_promo_url"
    assert set(d.patch) == {"apply_url", "apply_source", "updated_at"}
    assert d.patch["apply_url"] == GZ_URL


# ── migration ─────────────────────────────────────────────────────────────


def test_migration_195_allows_listing_page():
    from pathlib import Path

    sql = (
        Path(__file__).resolve().parents[3]
        / "infra/supabase/migrations/195_jobs_apply_source_listing_page.sql"
    ).read_text()
    allowed = set(re.findall(r"'([a-z_]+)'", sql.split("CHECK", 1)[1]))
    assert {"direct", "source_fallback", "enriched", "description_email",
            "description_url", "listing_page"} <= allowed
