"""Salary spotlight — daily salary-led social post (publish_kind salary_spotlight).

Pins the picker (newest salary-bearing job), the once-per-day cap, the
per-job dedup via channel_publish_log, the thin-description guard, and
the salary-card wiring (render_salary_card_local → image_url).
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import channel_publisher as cp
from app.services import salary_spotlight as ss


class _Query:
    """Chainable stub: every filter returns self; execute() yields .data."""

    def __init__(self, data):
        self._data = data

    def select(self, *a, **k):
        return self

    def eq(self, *a, **k):
        return self

    def gte(self, *a, **k):
        return self

    def is_(self, *a, **k):
        return self

    @property
    def not_(self):
        return self

    def order(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def execute(self):
        res = MagicMock()
        res.data = self._data
        res.count = len(self._data)
        return res


def _supabase(tables: dict[str, list]) -> MagicMock:
    s = MagicMock()
    s.table.side_effect = lambda name: _Query(tables.get(name, []))
    return s


def _settings() -> MagicMock:
    s = MagicMock()
    s.app_url = "https://zedapply.com"
    return s


_DESC = (
    "Senior accountant role: prepare statements, manage reconciliations, "
    "supervise clerks, and file ZRA returns on time."
)


def _job(jid: str = "job-1", **over) -> dict:
    base = {
        "id": jid,
        "title": "Senior Accountant",
        "company": "Zanaco",
        "location": "Lusaka",
        "closing_date": "2026-07-30",
        "salary_min": 1800000,  # ngwee → K18,000
        "salary_max": 2500000,  # ngwee → K25,000
        "description": _DESC,
    }
    base.update(over)
    return base


class TestSalarySpotlightPicker:
    @pytest.mark.asyncio
    async def test_posts_newest_eligible_job(self):
        supabase = _supabase({"jobs": [_job()], "channel_publish_log": []})
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "_wants_card_image", return_value=False
        ), patch.object(
            ss,
            "publish_text_to_channels",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": True},
        ) as mock_pub:
            result = await ss.publish_salary_spotlight(supabase)

        mock_pub.assert_awaited_once()
        assert mock_pub.await_args.kwargs["publish_kind"] == "salary_spotlight"
        assert mock_pub.await_args.kwargs["job_id"] == "job-1"
        text = mock_pub.await_args.args[1]
        assert "💰" in text
        assert "K18,000 – K25,000" in text
        assert "Senior Accountant at Zanaco" in text
        assert "https://zedapply.com/jobs/job-1" in text
        assert result == {"sent": 1, "skipped": 0, "job_id": "job-1"}

    @pytest.mark.asyncio
    async def test_daily_cap_blocks_second_post(self):
        # A successful salary_spotlight log row (today) trips the daily guard.
        supabase = _supabase(
            {"jobs": [_job()], "channel_publish_log": [{"id": "sent-today"}]}
        )
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "publish_text_to_channels", new_callable=AsyncMock
        ) as mock_pub:
            result = await ss.publish_salary_spotlight(supabase)
        mock_pub.assert_not_awaited()
        assert result["reason"] == "already_published_today"

    @pytest.mark.asyncio
    async def test_dedup_skips_already_spotlighted_job_and_picks_next(self):
        supabase = _supabase(
            {"jobs": [_job("job-old"), _job("job-new")], "channel_publish_log": []}
        )
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "_wants_card_image", return_value=False
        ), patch.object(
            ss, "_spotlight_posted_today", return_value=False
        ), patch.object(
            ss,
            "_already_published",
            new_callable=AsyncMock,
            side_effect=[True, False],  # job-old already had its spotlight
        ), patch.object(
            ss,
            "publish_text_to_channels",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": True},
        ) as mock_pub:
            result = await ss.publish_salary_spotlight(supabase)
        mock_pub.assert_awaited_once()
        assert mock_pub.await_args.kwargs["job_id"] == "job-new"
        assert result["sent"] == 1

    @pytest.mark.asyncio
    async def test_skips_thin_description(self):
        supabase = _supabase(
            {"jobs": [_job(description="too short")], "channel_publish_log": []}
        )
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "publish_text_to_channels", new_callable=AsyncMock
        ) as mock_pub:
            result = await ss.publish_salary_spotlight(supabase)
        mock_pub.assert_not_awaited()
        assert result["reason"] == "no_eligible_job"

    @pytest.mark.asyncio
    async def test_no_candidates(self):
        supabase = _supabase({"jobs": [], "channel_publish_log": []})
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "publish_text_to_channels", new_callable=AsyncMock
        ) as mock_pub:
            result = await ss.publish_salary_spotlight(supabase)
        mock_pub.assert_not_awaited()
        assert result == {"sent": 0, "skipped": 0, "reason": "no_eligible_job"}

    @pytest.mark.asyncio
    async def test_one_attempt_per_run_when_publish_gated(self):
        # Pacing gates every channel → all-False result. Must NOT try job 2.
        supabase = _supabase(
            {"jobs": [_job("job-1"), _job("job-2")], "channel_publish_log": []}
        )
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "_wants_card_image", return_value=False
        ), patch.object(
            ss,
            "publish_text_to_channels",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": False},
        ) as mock_pub:
            result = await ss.publish_salary_spotlight(supabase)
        mock_pub.assert_awaited_once()
        assert result["reason"] == "publish_failed"


class TestSalarySpotlightCard:
    @pytest.mark.asyncio
    async def test_renders_salary_card_and_passes_image_url(self):
        supabase = _supabase({"jobs": [_job()], "channel_publish_log": []})
        card = {"status": "success", "design_url": "https://cards/x.png"}
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "_wants_card_image", return_value=True
        ), patch.object(
            ss, "render_salary_card_local", new_callable=AsyncMock, return_value=card
        ) as mock_render, patch.object(
            ss,
            "publish_text_to_channels",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": True},
        ) as mock_pub:
            await ss.publish_salary_spotlight(supabase)

        fields = mock_render.await_args.args[0]
        assert fields["salary"] == "K18,000 – K25,000"
        assert fields["title"] == "Senior Accountant"
        assert mock_pub.await_args.kwargs["image_url"] == "https://cards/x.png"

    @pytest.mark.asyncio
    async def test_render_failure_still_posts_text_only(self):
        supabase = _supabase({"jobs": [_job()], "channel_publish_log": []})
        with patch.object(cp, "get_settings", return_value=_settings()), patch.object(
            ss, "_wants_card_image", return_value=True
        ), patch.object(
            ss,
            "render_salary_card_local",
            new_callable=AsyncMock,
            side_effect=ValueError("render exploded"),
        ), patch.object(
            ss,
            "publish_text_to_channels",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": True},
        ) as mock_pub:
            result = await ss.publish_salary_spotlight(supabase)
        assert mock_pub.await_args.kwargs["image_url"] is None
        assert result["sent"] == 1
