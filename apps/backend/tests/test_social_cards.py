"""Countdown + multi-job card templates: valid PNG output and upload shape."""
from io import BytesIO
from unittest.mock import MagicMock

import pytest
from PIL import Image

from app.services.social_cards import (
    _render_countdown_png,
    _render_multi_png,
    _render_salary_png,
    render_countdown_card,
    render_multi_job_card,
    render_salary_card_local,
)

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

_JOBS = [
    {"title": "Software Engineer", "company": "MTN", "closing_date": "18 Jul"},
    {"title": "Accountant", "company": "FNB", "closing_date": "20 Jul"},
    {"title": "Data Analyst", "company": "Airtel", "closing_date": "23 Jul"},
]


def _size(png: bytes):
    return Image.open(BytesIO(png)).size


class TestCountdownPng:
    def test_days_variant(self):
        png = _render_countdown_png(
            {"days": "3", "title": "Senior Accountant", "company": "Zanaco",
             "closing_date": "18 July 2026"}
        )
        assert png[:8] == _PNG_MAGIC
        assert _size(png) == (1080, 1080)

    def test_today_variant(self):
        png = _render_countdown_png(
            {"days": "0", "title": "Nurse", "company": "MoH", "closing_date": "Today"}
        )
        assert png[:8] == _PNG_MAGIC

    def test_empty_fields_render(self):
        assert _render_countdown_png({})[:8] == _PNG_MAGIC


class TestMultiPng:
    def test_renders_job_rows(self):
        png = _render_multi_png("Top jobs closing this week", _JOBS)
        assert png[:8] == _PNG_MAGIC
        assert _size(png) == (1080, 1080)

    def test_empty_list_renders(self):
        assert _render_multi_png("Nothing yet", [])[:8] == _PNG_MAGIC


class TestSalaryPng:
    def test_salary_hero_renders_1080(self):
        png = _render_salary_png(
            {
                "salary": "K18,000 – K25,000 / month",
                "title": "Senior Accountant",
                "company": "Zanaco",
                "location": "Lusaka",
                "deadline": "18 July 2026",
            }
        )
        assert png[:8] == _PNG_MAGIC
        assert _size(png) == (1080, 1080)

    def test_long_salary_string_wraps(self):
        png = _render_salary_png(
            {
                "salary": "K18,000 – K25,000 per month plus housing allowance",
                "title": "Engineer",
            }
        )
        assert png[:8] == _PNG_MAGIC

    def test_missing_salary_raises(self):
        with pytest.raises(ValueError):
            _render_salary_png({"title": "Engineer", "company": "MTN"})


class TestUploadShape:
    @pytest.mark.asyncio
    async def test_countdown_uploads_and_returns_url(self):
        supabase = MagicMock()
        bucket = MagicMock()
        bucket.get_public_url.return_value = "https://cdn/social-cards/countdown/x.png"
        supabase.storage.from_.return_value = bucket
        res = await render_countdown_card(
            {"days": "3", "title": "X", "company": "Y"}, supabase, slug="job-1"
        )
        assert res["provider"] == "local"
        assert res["design_url"].endswith(".png")
        assert res["design_id"].startswith("job-1/")

    @pytest.mark.asyncio
    async def test_roundup_uploads_and_returns_url(self):
        supabase = MagicMock()
        bucket = MagicMock()
        bucket.get_public_url.return_value = "https://cdn/social-cards/roundup/x.png"
        supabase.storage.from_.return_value = bucket
        res = await render_multi_job_card("Top jobs", _JOBS, supabase)
        assert res["status"] == "success"
        assert res["design_url"].endswith(".png")

    @pytest.mark.asyncio
    async def test_salary_card_uploads_and_returns_url(self):
        supabase = MagicMock()
        bucket = MagicMock()
        bucket.get_public_url.return_value = "https://cdn/social-cards/salary/x.png"
        supabase.storage.from_.return_value = bucket
        res = await render_salary_card_local(
            {"salary": "K18,000 – K25,000 / month", "title": "Accountant"},
            supabase,
            slug="job-9",
        )
        assert res["provider"] == "local"
        assert res["design_url"].endswith(".png")
        assert res["design_id"].startswith("job-9/")

    @pytest.mark.asyncio
    async def test_salary_card_without_salary_raises(self):
        supabase = MagicMock()
        with pytest.raises(ValueError):
            await render_salary_card_local({"title": "Accountant"}, supabase)
