"""Roundup split quality gate (supply round 2, decision 1)."""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.deep_enrich import DeepEnrichRole, enrich_job_deep
from app.services.roundup_children import (
    REASON_EXPIRED,
    REASON_KEEP,
    REASON_NO_DATE_STALE,
    REASON_NO_OWN_APPLY,
    RoundupChildStats,
    evaluate_roundup_child,
)

TODAY = date(2026, 11, 29)


def _role(**kw):
    base = {"title": "Accountant", "description_md": "## Role\n\n" + "Do accounting work. " * 5}
    base.update(kw)
    return DeepEnrichRole.model_validate(base)


def _parent(**kw):
    base = {
        "id": "p1",
        "title": "Jobs roundup",
        "company": "Roundup Co",
        "source_url": "https://jobwebzambia.com/roundup-1",
        "apply_url": "https://jobwebzambia.com/roundup-1",
        "apply_email": None,
        "contact_phone": None,
        "posted_at": "2026-11-27T00:00:00Z",
    }
    base.update(kw)
    return base


def test_child_without_own_apply_path_is_dropped():
    keep, reason = evaluate_roundup_child(
        _role(closing_date=TODAY + timedelta(days=5)), _parent(), today=TODAY
    )
    assert (keep, reason) == (False, REASON_NO_OWN_APPLY)


def test_child_apply_url_equal_to_parent_is_not_own():
    role = _role(apply_url="https://jobwebzambia.com/roundup-1/", closing_date=TODAY)
    assert evaluate_roundup_child(role, _parent(), today=TODAY)[1] == REASON_NO_OWN_APPLY


def test_email_equal_to_parent_email_is_not_own():
    role = _role(apply_email="hr@x.zm", closing_date=TODAY)
    keep, reason = evaluate_roundup_child(role, _parent(apply_email="HR@x.zm"), today=TODAY)
    assert (keep, reason) == (False, REASON_NO_OWN_APPLY)


@pytest.mark.parametrize(
    "kw",
    [
        {"apply_url": "https://acme.example/careers/accountant"},
        {"apply_email": "jobs@acme.zm"},
        {"contact_phone": "+260970000003"},
    ],
)
def test_own_apply_path_with_future_date_kept(kw):
    role = _role(closing_date=TODAY + timedelta(days=3), **kw)
    assert evaluate_roundup_child(role, _parent(), today=TODAY) == (True, REASON_KEEP)


def test_closing_today_is_still_open():
    role = _role(apply_email="jobs@acme.zm", closing_date=TODAY)
    assert evaluate_roundup_child(role, _parent(), today=TODAY)[0] is True


def test_past_closing_date_dropped():
    role = _role(apply_email="jobs@acme.zm", closing_date=TODAY - timedelta(days=1))
    assert evaluate_roundup_child(role, _parent(), today=TODAY) == (False, REASON_EXPIRED)


def test_no_date_recent_post_kept_and_stale_post_dropped():
    role = _role(apply_email="jobs@acme.zm")
    assert evaluate_roundup_child(role, _parent(), today=TODAY)[0] is True
    stale = _parent(posted_at="2026-10-01T00:00:00Z")
    assert evaluate_roundup_child(role, stale, today=TODAY) == (False, REASON_NO_DATE_STALE)
    undated = _parent(posted_at=None, created_at=None)
    assert evaluate_roundup_child(role, undated, today=TODAY)[1] == REASON_NO_DATE_STALE


def test_stats_summary_counts():
    s = RoundupChildStats()
    for r in (REASON_KEEP, REASON_NO_OWN_APPLY, REASON_NO_OWN_APPLY, REASON_EXPIRED, REASON_NO_DATE_STALE):
        s.record(r)
    assert s.kept == 1 and s.dropped == 4
    assert "no_own_apply=2" in s.summary()


@pytest.mark.asyncio
async def test_enrich_split_only_inserts_qualifying_children(caplog):
    future = date.today() + timedelta(days=10)
    roles = [
        _role(title="Keep Me", apply_url="https://acme.example/apply/1", closing_date=future),
        _role(title="No Apply", closing_date=future),
        _role(title="Expired", apply_url="https://acme.example/apply/3", closing_date=date.today() - timedelta(days=2)),
    ]
    parent = _parent(posted_at=None)
    supabase = MagicMock()
    table = supabase.table.return_value
    for attr in ("select", "eq", "limit", "update", "insert"):
        getattr(table, attr).return_value = table
    table.execute.return_value = MagicMock(data=[{"id": "x"}])
    inserted = AsyncMock(side_effect=["child-1"])
    with (
        patch("app.services.deep_enrich.fetch_source_page", new_callable=AsyncMock, return_value=(200, "<html>x</html>")),
        patch("app.services.deep_enrich.extract_page_text_for_description", return_value="Roundup of jobs in Lusaka " * 10),
        patch("app.services.deep_enrich._call_deep_enrich_llm", new_callable=AsyncMock, return_value=roles),
        patch("app.services.deep_enrich._insert_child_job", inserted),
        caplog.at_level("INFO"),
    ):
        result = await enrich_job_deep(supabase, parent, llm_client=MagicMock())

    assert result.outcome == "split"
    assert inserted.await_count == 1
    assert inserted.await_args.args[2].title == "Keep Me"
    assert "kept=1 dropped=2" in (result.detail or "")
    assert any("roundup split" in r.message and "no_own_apply=1" in r.message for r in caplog.records)
