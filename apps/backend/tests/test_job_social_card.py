"""Tests for job_social_card: field building, card reuse, og-URL persistence."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.job_social_card import (
    build_job_card_fields,
    format_kwacha,
    get_or_render_job_card,
)

JOB = {
    "id": "job-1",
    "title": "Accountant",
    "company": "FNB Zambia",
    "location": "Lusaka",
    "closing_date": "2026-07-20",
    "salary_min": 1_800_000,  # ngwee -> K18,000
    "salary_max": 2_500_000,  # ngwee -> K25,000
}


class TestBuildFields:
    def test_fields_include_qr_deep_link_and_salary(self):
        fields = build_job_card_fields(JOB)
        assert fields["title"] == "Accountant"
        assert fields["salary"] == "K18,000 – K25,000"
        assert fields["qr_url"].endswith("/jobs/job-1")
        assert fields["qr_url"].startswith("http")
        assert fields["category"] == "New Job"

    def test_missing_id_means_no_qr_url(self):
        fields = build_job_card_fields({"title": "X"})
        assert fields["qr_url"] == ""

    def test_format_kwacha(self):
        assert format_kwacha(1_800_000) == "K18,000"
        assert format_kwacha(None) == ""
        assert format_kwacha(0) == ""


class TestGetOrRenderJobCard:
    @pytest.mark.asyncio
    async def test_reuses_persisted_url_without_rendering(self):
        supabase = MagicMock()
        with patch(
            "app.services.job_social_card.render_job_card_local",
            new_callable=AsyncMock,
        ) as render:
            url = await get_or_render_job_card(
                supabase, {**JOB, "social_card_url": "https://cdn/x.png"}
            )
        assert url == "https://cdn/x.png"
        render.assert_not_awaited()
        supabase.table.assert_not_called()

    @pytest.mark.asyncio
    async def test_renders_and_persists_url_on_miss(self):
        supabase = MagicMock()
        with patch(
            "app.services.job_social_card.render_job_card_local",
            new_callable=AsyncMock,
            return_value={"status": "success", "design_url": "https://cdn/new.png"},
        ) as render:
            url = await get_or_render_job_card(supabase, dict(JOB))
        assert url == "https://cdn/new.png"
        render.assert_awaited_once()
        supabase.table.assert_called_with("jobs")
        supabase.table.return_value.update.assert_called_once_with(
            {"social_card_url": "https://cdn/new.png"}
        )
        supabase.table.return_value.update.return_value.eq.assert_called_once_with(
            "id", "job-1"
        )

    @pytest.mark.asyncio
    async def test_persist_failure_is_best_effort(self):
        supabase = MagicMock()
        supabase.table.return_value.update.side_effect = Exception("db down")
        with patch(
            "app.services.job_social_card.render_job_card_local",
            new_callable=AsyncMock,
            return_value={"status": "success", "design_url": "https://cdn/new.png"},
        ):
            url = await get_or_render_job_card(supabase, dict(JOB))
        # Publisher still gets the URL even though the og persistence failed.
        assert url == "https://cdn/new.png"

    @pytest.mark.asyncio
    async def test_render_failure_returns_none(self):
        supabase = MagicMock()
        with patch(
            "app.services.job_social_card.render_job_card_local",
            new_callable=AsyncMock,
            side_effect=ValueError("render blew up"),
        ):
            url = await get_or_render_job_card(supabase, dict(JOB))
        assert url is None
        supabase.table.return_value.update.assert_not_called()
