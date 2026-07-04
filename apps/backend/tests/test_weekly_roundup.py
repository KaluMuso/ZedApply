"""Weekly roundup: dedup, job selection, and single card+caption publish."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import weekly_roundup as wr


class _QB:
    def __init__(self, store):
        self.store = store
        self._table = None

    def _t(self, name):
        self._table = name
        return self

    def select(self, *a, **k):
        return self

    def eq(self, *a, **k):
        return self

    def gte(self, *a, **k):
        return self

    def lte(self, *a, **k):
        return self

    def order(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def execute(self):
        res = MagicMock()
        res.data = self.store.get(self._table, [])
        return res


def _supabase(tables):
    s = MagicMock()
    qb = _QB(tables)
    s.table.side_effect = lambda name: qb._t(name)
    return s


_JOBS = [
    {"id": "j1", "title": "Nurse", "company": "MoH", "closing_date": "2026-07-10"},
    {"id": "j2", "title": "Accountant", "company": "FNB", "closing_date": "2026-07-11"},
]


@pytest.mark.asyncio
async def test_skips_when_already_posted_this_week():
    supabase = _supabase({"channel_publish_log": [{"id": "already"}]})
    with patch.object(wr, "publish_text_to_channels", new_callable=AsyncMock) as pub:
        result = await wr.run_weekly_roundup(supabase)
    pub.assert_not_awaited()
    assert result["published"] == 0
    assert result.get("reason") == "already_posted_this_week"


@pytest.mark.asyncio
async def test_publishes_roundup_with_card():
    supabase = _supabase({"channel_publish_log": [], "jobs": _JOBS})
    with patch.object(wr, "_wants_card_image", return_value=True), patch.object(
        wr,
        "render_multi_job_card",
        new_callable=AsyncMock,
        return_value={"design_url": "https://cdn/roundup.png"},
    ) as card, patch.object(
        wr,
        "publish_text_to_channels",
        new_callable=AsyncMock,
        return_value={"whatsapp_channel": True},
    ) as pub, patch.object(wr, "get_settings", return_value=MagicMock(app_url="https://z.com")):
        result = await wr.run_weekly_roundup(supabase)
    card.assert_awaited_once()
    pub.assert_awaited_once()
    assert pub.await_args.kwargs["publish_kind"] == "weekly_roundup"
    assert pub.await_args.kwargs["image_url"] == "https://cdn/roundup.png"
    assert result["published"] == 1
    assert result["jobs"] == 2


@pytest.mark.asyncio
async def test_no_jobs_skips():
    supabase = _supabase({"channel_publish_log": [], "jobs": []})
    with patch.object(wr, "publish_text_to_channels", new_callable=AsyncMock) as pub:
        result = await wr.run_weekly_roundup(supabase)
    pub.assert_not_awaited()
    assert result.get("reason") == "no_jobs"
