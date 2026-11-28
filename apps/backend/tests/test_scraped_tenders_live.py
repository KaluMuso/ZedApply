"""Scraped tenders go live as 'unverified'; backfill script publishes old hidden ones."""
import importlib.util
import pathlib
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.services.force_scrape import _insert_tender
from app.services.scraped_tenders import build_scraped_tender_row

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)
FUTURE = (NOW + timedelta(days=10)).isoformat()
PAST = (NOW - timedelta(days=1)).isoformat()


class Q:
    def __init__(self, db, name):
        self.db, self.name, self.filters, self.op, self.payload = db, name, [], "select", None

    def select(self, *a, **k): return self
    def limit(self, *a): return self
    def eq(self, k, v):
        self.filters.append((k, v)); return self
    def insert(self, p):
        self.op, self.payload = "insert", p; return self
    def update(self, p):
        self.op, self.payload = "update", p; return self

    def execute(self):
        rows = self.db.tables.setdefault(self.name, [])
        if self.op == "insert":
            self.db.inserts.append((self.name, self.payload)); return type("R", (), {"data": [self.payload]})
        match = [r for r in rows if all(r.get(k) == v for k, v in self.filters)]
        if self.op == "update":
            self.db.updates.append((self.name, self.payload, list(self.filters)))
            for r in match: r.update(self.payload)
        return type("R", (), {"data": match})


class DB:
    def __init__(self, **tables):
        self.tables, self.inserts, self.updates = tables, [], []
    def table(self, name): return Q(self, name)


def test_row_is_live_and_unverified_by_default():
    row = build_scraped_tender_row(company_name="ZPPA", title=" T ", apply_url="https://x/1",
                                   item={"closing_date": FUTURE}, now=NOW)
    assert row["is_active"] is True and row["authenticity_status"] == "unverified"
    assert row["title"] == "T"


def test_row_hidden_when_setting_off(monkeypatch):
    monkeypatch.setenv("SCRAPED_TENDERS_AUTO_PUBLISH", "false")
    get_settings.cache_clear()
    try:
        row = build_scraped_tender_row(company_name="ZPPA", title="T", apply_url="u",
                                       item={"closing_date": FUTURE}, now=NOW)
        assert row["is_active"] is False and row["authenticity_status"] == "unverified"
    finally:
        monkeypatch.delenv("SCRAPED_TENDERS_AUTO_PUBLISH")
        get_settings.cache_clear()


def test_guards_skip_closed_and_empty_title_and_fallback_date():
    assert build_scraped_tender_row(company_name="Z", title="T", apply_url="u",
                                    item={"closing_date": PAST}, now=NOW) is None
    assert build_scraped_tender_row(company_name="Z", title="  ", apply_url="u",
                                    item={"closing_date": FUTURE}, now=NOW) is None
    row = build_scraped_tender_row(company_name="Z", title="T", apply_url="u",
                                   item={"closing_date": "soon"}, now=NOW)
    assert row["closing_date"] == (NOW + timedelta(days=14)).isoformat()


def test_force_scrape_insert_publishes_and_dedupes():
    db = DB(tenders=[])
    assert _insert_tender(db, company_name="ZPPA", title="T", apply_url="u",
                          item={"closing_date": FUTURE}, now=NOW) is True
    name, payload = db.inserts[0]
    assert name == "tenders" and payload["is_active"] is True
    assert payload["authenticity_status"] == "unverified"
    db2 = DB(tenders=[{"source_url": "u", "id": "1"}])
    assert _insert_tender(db2, company_name="ZPPA", title="T", apply_url="u",
                          item={"closing_date": FUTURE}, now=NOW) is False
    assert not db2.inserts


def _script():
    path = pathlib.Path(__file__).parent.parent / "scripts" / "publish_unverified_scraped_tenders.py"
    spec = importlib.util.spec_from_file_location("publish_script", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _t(id, **kw):
    base = {"id": id, "title": id, "procuring_entity": "ZPPA", "is_active": False,
            "authenticity_status": "unverified", "closing_date": FUTURE,
            "authenticity_verified_at": None, "authenticity_verified_by_user_id": None,
            "authenticity_notes": None, "created_at": PAST, "updated_at": PAST}
    base.update(kw)
    return base


def _db():
    return DB(
        scrape_targets=[{"company_name": "ZPPA", "target_type": "tenders"}],
        tenders=[
            _t("ok"),
            _t("no-date", closing_date=None),
            _t("closed", closing_date=PAST),
            _t("other-source", procuring_entity="Manual Ltd"),
            _t("admin-note", authenticity_notes="deactivated: dup"),
            _t("admin-edited", updated_at=NOW.isoformat()),
            _t("already-live", is_active=True),
            _t("verified", authenticity_status="verified"),
        ],
    )


def test_backfill_dry_run_writes_nothing():
    db = _db()
    res = _script().run(db, apply=False, now=NOW)
    assert res["eligible"] == 2 and res["published"] == 0 and not db.updates


def test_backfill_apply_publishes_only_eligible():
    db = _db()
    res = _script().run(db, apply=True, now=NOW)
    assert res["published"] == 2
    live = {r["id"] for r in db.tables["tenders"] if r["is_active"]}
    assert live == {"ok", "no-date", "already-live"}
