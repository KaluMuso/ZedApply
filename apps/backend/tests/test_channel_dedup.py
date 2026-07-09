"""Dedup guards for the every-5-minute auto-publish cron.

Without these, publish_deadline_reminders re-posts each closing job to the
WhatsApp channel every 5 minutes, and run_behavioral_content_engine re-posts
its market-insight messages every 5 minutes. These tests pin the guards.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import behavioral_content
from app.services import channel_publisher as cp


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


def _settings(days: str = "4,2,1") -> MagicMock:
    s = MagicMock()
    s.deadline_reminder_days = days
    s.app_url = "https://zedapply.com"
    return s


class TestDeadlineDedup:
    @pytest.mark.asyncio
    async def test_skips_job_already_published_for_offset(self):
        supabase = _supabase(
            {
                "jobs": [{"id": "job-1", "title": "Nurse", "company": "MoH"}],
                "channel_publish_log": [{"id": "already"}],  # dedup hit
            }
        )
        with patch.object(cp, "get_settings", return_value=_settings("4")), patch.object(
            cp, "publish_text_to_channels", new_callable=AsyncMock
        ) as mock_pub:
            result = await cp.publish_deadline_reminders(supabase)
        mock_pub.assert_not_awaited()
        assert result["sent"] == 0
        assert result["skipped"] >= 1

    @pytest.mark.asyncio
    async def test_publishes_when_not_yet_sent(self):
        supabase = _supabase(
            {
                # Deadline alerts require a real description (>=80 chars) so the
                # linked job page isn't empty.
                "jobs": [
                    {
                        "id": "job-1",
                        "title": "Nurse",
                        "company": "MoH",
                        "description": "Registered nurse position at the Ministry of Health. "
                        "Provide patient care, administer treatments, keep records.",
                    }
                ],
                "channel_publish_log": [],  # nothing sent yet
            }
        )
        with patch.object(cp, "get_settings", return_value=_settings("4")), patch.object(
            cp,
            "publish_text_to_channels",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": True},
        ) as mock_pub, patch.object(
            cp, "get_or_render_job_card", new_callable=AsyncMock
        ) as mock_card:
            result = await cp.publish_deadline_reminders(supabase)
        mock_pub.assert_awaited_once()
        # publish_kind carries the offset so each day dedups independently.
        assert mock_pub.await_args.kwargs["publish_kind"] == "deadline_4d"
        assert result["sent"] == 1
        # og:image warm-up: the linked job page must have a static card ready
        # before the link goes out, or WhatsApp's crawler may show no preview
        # at all while it round-trips the dynamic /api/og render.
        mock_card.assert_awaited_once()
        assert mock_card.await_args.args[1]["id"] == "job-1"

    @pytest.mark.asyncio
    async def test_skips_job_without_description(self):
        """A near-empty job page must never be advertised (July 6: an empty
        review-gated 'ACCOUNTS CLERK' scrape got posted to Facebook)."""
        supabase = _supabase(
            {
                "jobs": [{"id": "job-thin", "title": "Clerk", "company": "X", "description": ""}],
                "channel_publish_log": [],
            }
        )
        with patch.object(cp, "get_settings", return_value=_settings("4")), patch.object(
            cp,
            "publish_text_to_channels",
            new_callable=AsyncMock,
        ) as mock_pub:
            result = await cp.publish_deadline_reminders(supabase)
        mock_pub.assert_not_awaited()
        assert result["sent"] == 0
        assert result["skipped"] >= 1


class TestDeadlineCardWarmUp:
    @pytest.mark.asyncio
    async def test_card_render_failure_does_not_block_the_post(self):
        """get_or_render_job_card raising must not prevent the reminder from
        sending — the warm-up is best-effort, the link preview degrading to
        the dynamic route is acceptable, silently dropping the post is not."""
        supabase = _supabase(
            {
                "jobs": [
                    {
                        "id": "job-2",
                        "title": "Driver",
                        "company": "Acme",
                        "description": "Drive company vehicles safely between sites, "
                        "maintain logs, assist with loading and deliveries daily.",
                    }
                ],
                "channel_publish_log": [],
            }
        )
        with patch.object(cp, "get_settings", return_value=_settings("4")), patch.object(
            cp,
            "publish_text_to_channels",
            new_callable=AsyncMock,
            return_value={"whatsapp_channel": True},
        ) as mock_pub, patch.object(
            cp,
            "get_or_render_job_card",
            new_callable=AsyncMock,
            side_effect=RuntimeError("render service down"),
        ):
            result = await cp.publish_deadline_reminders(supabase)
        mock_pub.assert_awaited_once()
        assert result["sent"] == 1


class TestDeadlineOffsets:
    def test_parses_csv(self):
        with patch.object(cp, "get_settings", return_value=_settings("4, 2, 1")):
            assert cp._deadline_offsets() == [4, 2, 1]

    def test_falls_back_on_garbage(self):
        with patch.object(cp, "get_settings", return_value=_settings("")):
            assert cp._deadline_offsets() == [4, 2, 1]


class TestBehavioralOncePerDay:
    @pytest.mark.asyncio
    async def test_skips_when_already_published_today(self):
        supabase = MagicMock()
        settings = MagicMock()
        settings.behavioral_content_auto_publish = True
        with patch.object(
            behavioral_content, "get_settings", return_value=settings
        ), patch.object(
            behavioral_content,
            "build_behavioral_payload",
            new_callable=AsyncMock,
            return_value={"posts": ["hook a", "hook b"], "social_hooks": ["h"]},
        ), patch.object(
            behavioral_content, "_published_behavioral_today", return_value=True
        ), patch.object(
            behavioral_content, "publish_text_to_channels", new_callable=AsyncMock
        ) as mock_pub:
            result = await behavioral_content.run_behavioral_content_engine(supabase)
        mock_pub.assert_not_awaited()
        assert result["published"] == 0
        assert result.get("reason") == "already_published_today"

    def test_published_today_true_when_row_exists(self):
        supabase = _supabase({"channel_publish_log": [{"id": "x"}]})
        assert behavioral_content._published_behavioral_today(supabase) is True

    def test_published_today_false_when_empty(self):
        supabase = _supabase({"channel_publish_log": []})
        assert behavioral_content._published_behavioral_today(supabase) is False
