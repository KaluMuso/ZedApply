"""Tests for growth insights and retention services."""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.growth_insights import _build_content_hooks, fetch_growth_insights
from app.services.user_retention import _last_activity, run_retention_campaign

NOW = datetime(2026, 6, 24, 10, 0, tzinfo=timezone.utc)


class TestBuildContentHooks:
    def test_generates_hooks_from_insights(self):
        insights = {
            "active_jobs": 500,
            "new_jobs_today": 12,
            "jobs_closing_this_week": 8,
            "category_counts": {"accounting": 25, "graduate": 10},
            "top_matched_jobs_this_week": [
                {"title": "Accountant", "company": "Zambeef"}
            ],
            "jobs_by_location": [{"location": "Lusaka", "count": 200}],
        }
        hooks = _build_content_hooks(insights)
        assert len(hooks) >= 3
        headlines = [h["headline"] for h in hooks]
        assert any("12 new job" in h for h in headlines)
        assert any("accounting" in h.lower() for h in headlines)


class TestLastActivity:
    def test_picks_most_recent_timestamp(self):
        row = {
            "last_notification_at": "2026-06-01T00:00:00+00:00",
            "last_auto_match_at": "2026-06-15T00:00:00+00:00",
            "updated_at": "2026-06-10T00:00:00+00:00",
            "created_at": "2026-01-01T00:00:00+00:00",
        }
        last = _last_activity(row)
        assert last is not None
        assert last.day == 15


class TestFetchGrowthInsights:
    @pytest.mark.asyncio
    async def test_returns_content_hooks(self, fake_supabase):
        fake_supabase.table = MagicMock(return_value=FakeGrowthQuery())
        result = await fetch_growth_insights(fake_supabase)
        assert "content_hooks" in result
        assert "site_url" in result
        assert isinstance(result["content_hooks"], list)


class TestRetentionCampaign:
    @pytest.mark.asyncio
    async def test_skips_when_no_matches(self, fake_supabase):
        with patch(
            "app.services.user_retention._eligible_inactive_users",
            new_callable=AsyncMock,
            return_value=[{"id": "u1", "email": "a@b.com", "alert_frequency": "daily"}],
        ), patch(
            "app.services.user_retention._select_digest_matches",
            new_callable=AsyncMock,
            return_value=[],
        ):
            stats = await run_retention_campaign(fake_supabase, tier="7d")
        assert stats["skipped"] == 1


class FakeGrowthQuery:
    """Minimal fake query chain for growth insights tests."""

    def select(self, *args, **kwargs):
        return self

    def eq(self, *args, **kwargs):
        return self

    def gte(self, *args, **kwargs):
        return self

    def lte(self, *args, **kwargs):
        return self

    def not_(self):
        return self

    def is_(self, *args, **kwargs):
        return self

    def order(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def in_(self, *args, **kwargs):
        return self

    def neq(self, *args, **kwargs):
        return self

    def execute(self):
        result = MagicMock()
        result.data = []
        result.count = 0
        return result
