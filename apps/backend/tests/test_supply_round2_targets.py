"""Supply round 2: target-job quality path, yield stats, dead targets, expiry sweep."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.dead_scrape_targets import (
    count_published_by_target,
    evaluate_targets,
)
from app.services.scrape_target_status import compute_target_yield, record_target_result
from app.services.target_job_ingest import SKIP_EXPIRED, build_target_job_row, ingest_target_job

TODAY = date(2026, 11, 29)
LONG_DESC = "Responsible for financial reporting and reconciliations. " * 8
MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "infra"
    / "supabase"
    / "migrations"
    / "199_supply_round2.sql"
)


# ── decision 4: target jobs follow the board-job quality path ──────────────


def test_target_job_with_description_publishes():
    row, skip = build_target_job_row(
        target_id="t1",
        company_name="Acme",
        title="Accountant",
        listing_url="https://acme.example/careers/accountant",
        item={"location": "Lusaka", "description": LONG_DESC, "closing_date": "2026-12-20"},
        today=TODAY,
    )
    assert skip is None
    assert row["apply_url"] == "https://acme.example/careers/accountant"
    assert row["apply_source"] == "source_fallback"
    assert row["closing_date"] == "2026-12-20"
    assert row["scrape_target_id"] == "t1"
    assert row["is_active"] is True
    assert row["is_review_required"] is False


def test_target_job_without_deadline_gets_default_and_thin_content_reviews():
    row, _ = build_target_job_row(
        target_id=None,
        company_name="Acme",
        title="Clerk",
        listing_url="https://acme.example/careers/clerk",
        item={"description": ""},
        today=TODAY,
    )
    assert row["closing_date"] == (TODAY + timedelta(days=14)).isoformat()
    # not publicly listable until deep-enrich supplies a real description
    assert row["is_review_required"] is True or row["is_active"] is False
    assert "scrape_target_id" not in row


def test_target_job_expired_is_skipped():
    row, skip = build_target_job_row(
        target_id="t1",
        company_name="Acme",
        title="Old",
        listing_url="https://acme.example/j/1",
        item={"closing_date": "2026-11-01"},
        today=TODAY,
    )
    assert row is None and skip == SKIP_EXPIRED


def test_target_job_promo_or_aggregator_link_is_not_an_apply_path():
    row, _ = build_target_job_row(
        target_id="t1",
        company_name="Acme",
        title="Clerk",
        listing_url="https://www.airtelmoney.co.zm/promo",
        item={"description": LONG_DESC},
        today=TODAY,
    )
    assert not row.get("apply_url")
    assert row["is_active"] is False


class _Table:
    def __init__(self, db, name):
        self.db, self.name, self.filters = db, name, []
        self._insert = None

    def select(self, *_a, **_k):
        return self

    def eq(self, col, val):
        self.filters.append((col, val))
        return self

    def insert(self, row):
        self._insert = row
        return self

    def execute(self):
        if self._insert is not None:
            self.db.rows[self.name].append(self._insert)
            return MagicMock(data=[self._insert])
        data = [
            r
            for r in self.db.rows[self.name]
            if all(r.get(c) == v for c, v in self.filters)
        ]
        return MagicMock(data=data)


class _Db:
    def __init__(self):
        self.rows = {"jobs": []}

    def table(self, name):
        return _Table(self, name)


@pytest.mark.asyncio
async def test_ingest_target_job_inserts_then_dedupes():
    db = _Db()
    kwargs = dict(
        target_id="t1",
        company_name="Acme",
        title="Accountant",
        listing_url="https://acme.example/careers/accountant",
        item={"description": LONG_DESC},
    )
    with patch(
        "app.services.target_job_ingest.generate_embedding",
        new=AsyncMock(return_value=[0.0] * 768),
    ):
        assert await ingest_target_job(db, **kwargs) == "inserted"
        assert await ingest_target_job(db, **kwargs) == "duplicate"
    assert len(db.rows["jobs"]) == 1
    assert db.rows["jobs"][0]["embedding"]


# ── decision 4: per-target yield stat ──────────────────────────────────────


class _YieldTable:
    def __init__(self, rows):
        self.rows = rows

    def __getattr__(self, name):
        def chain(*_a, **_k):
            return self

        return chain

    def execute(self):
        return MagicMock(data=self.rows)


def test_compute_target_yield_counts_found_and_published():
    jobs = [
        {"scrape_target_id": "t1", "is_active": True, "is_review_required": False},
        {"scrape_target_id": "t1", "is_active": True, "is_review_required": True},
        {"scrape_target_id": "t1", "is_active": False, "is_review_required": True},
        {"scrape_target_id": "t2", "is_active": True, "is_review_required": False},
    ]
    tenders = [{"is_active": True}, {"is_active": False}]
    sb = MagicMock()
    sb.table.side_effect = lambda n: _YieldTable(jobs if n == "jobs" else tenders)
    targets = [
        {"id": "t1", "company_name": "A", "target_type": "jobs"},
        {"id": "t2", "company_name": "B"},
        {"id": "t3", "company_name": "ZRA", "target_type": "tenders"},
    ]
    out = compute_target_yield(sb, targets)
    assert out["t1"] == {"found": 3, "published": 1}
    assert out["t2"] == {"found": 1, "published": 1}
    assert out["t3"] == {"found": 2, "published": 1}


def test_compute_target_yield_never_raises():
    sb = MagicMock()
    sb.table.side_effect = RuntimeError("db down")
    out = compute_target_yield(sb, [{"id": "t1", "company_name": "A"}])
    assert out == {"t1": {"found": 0, "published": 0}}


def test_record_target_result_tracks_empty_runs():
    sb = MagicMock()
    now = datetime.now(timezone.utc)
    record_target_result(sb, {"id": "t1", "consecutive_empty_runs": 2}, now, items_found=0, new_inserted=0)
    patch_ = sb.table.return_value.update.call_args_list[0].args[0]
    assert patch_["last_status"] == "ok" and patch_["consecutive_empty_runs"] == 3
    record_target_result(sb, {"id": "t1", "consecutive_empty_runs": 2}, now, items_found=4, new_inserted=1)
    patch_ = sb.table.return_value.update.call_args_list[1].args[0]
    assert patch_["consecutive_empty_runs"] == 0 and patch_["last_new_inserted"] == 1


# ── decision 5: dead-target detection ──────────────────────────────────────

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)
OLD = (NOW - timedelta(days=200)).isoformat()


def _t(**kw):
    base = {"id": "t", "company_name": "X", "url": "https://x", "is_active": True, "created_at": OLD}
    base.update(kw)
    return base


def test_dead_when_zero_published_and_enough_failures_or_empties():
    targets = [
        _t(id="a", consecutive_failures=5),
        _t(id="b", consecutive_empty_runs=3),
        _t(id="c", consecutive_failures=5),  # has published jobs
        _t(id="d", consecutive_failures=1, consecutive_empty_runs=1),  # not enough runs
        _t(id="e", consecutive_failures=9, created_at=(NOW - timedelta(days=10)).isoformat()),  # too young
        _t(id="f", consecutive_failures=9, is_active=False),
    ]
    v = {x.target_id: x for x in evaluate_targets(targets, {"c": 4}, now=NOW)}
    assert [k for k, x in v.items() if x.dead] == ["a", "b"]
    assert "published" in v["c"].reason and "younger" in v["e"].reason


def test_count_published_matches_target_id_or_company_name():
    jobs = [
        {"scrape_target_id": "t1", "company": "Other", "is_active": True, "is_review_required": False},
        {"scrape_target_id": None, "company": "Bank Of Zambia", "is_active": True, "is_review_required": False},
        {"scrape_target_id": "t1", "company": "Other", "is_active": True, "is_review_required": True},
    ]
    sb = MagicMock()
    sb.table.side_effect = lambda n: _YieldTable(jobs)
    targets = [
        {"id": "t1", "company_name": "Acme"},
        {"id": "t2", "company_name": "Bank of Zambia"},
        {"id": "t3", "company_name": "Nobody"},
    ]
    out = count_published_by_target(sb, targets, since_iso="2026-01-01")
    assert out == {"t1": 1, "t2": 1, "t3": 0}


def test_disable_script_dry_run_changes_nothing(monkeypatch, capsys):
    import importlib.util

    path = Path(__file__).resolve().parents[3] / "scripts" / "disable_dead_scrape_targets.py"
    spec = importlib.util.spec_from_file_location("disable_dead_scrape_targets", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    updates: list = []

    class Sb:
        def table(self, name):
            t = MagicMock()
            if name == "scrape_targets":
                t.select.return_value.execute.return_value = MagicMock(
                    data=[_t(id="dead", company_name="MCAZ", consecutive_empty_runs=6)]
                )
                t.update.side_effect = lambda p: (updates.append(p), t)[1]
            else:
                t.select.return_value.gte.return_value.eq.return_value.limit.return_value.execute.return_value = MagicMock(data=[])
            return t

    monkeypatch.setattr(mod, "_client", lambda: Sb())
    assert mod.main([]) == 0
    assert updates == []
    assert "DISABLE" in capsys.readouterr().out
    assert mod.main(["--apply"]) == 0
    assert updates == [{"is_active": False}]


# ── decision 2: expired-job sweep migration + admin endpoint ───────────────


def test_expiry_migration_sets_reason_uses_lusaka_date_and_reschedules_cron():
    sql = MIGRATION.read_text()
    assert "Africa/Lusaka" in sql
    assert "deactivation_reason = 'expired'" in sql
    assert "closure_reason" in sql and "closed_at" in sql
    assert "DELETE FROM" not in sql.upper()
    assert "zedcv-deactivate-expired-jobs" in sql and "'30 23 * * *'" in sql
    assert "pg_extension" in sql  # guarded like migration 141


@pytest.mark.parametrize("rpc_data,expected", [(7, 7), ([5], 5), ({"count": 3}, 3), (None, 0)])
def test_bulk_deactivate_expired_parses_rpc_result(rpc_data, expected):
    from app.api.v1.admin import bulk_deactivate_expired

    sb = MagicMock()
    sb.rpc.return_value.execute.return_value = MagicMock(data=rpc_data)
    out = bulk_deactivate_expired(supabase=sb, current_user={"id": "a"})
    assert out["deactivated"] == expected
    sb.rpc.assert_called_once_with("deactivate_expired_jobs", {})
