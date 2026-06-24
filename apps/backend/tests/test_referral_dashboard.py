"""Tests for referral dashboard aggregation."""
from unittest.mock import MagicMock

from app.services.referral_dashboard import build_referral_dashboard


class NotProxy:
    def __init__(self, query: "TableQuery"):
        self._query = query

    def is_(self, col, val):
        self._query._filters.append(("not_is_null", col, val))
        return self._query


class TableQuery:
    def __init__(self, tables: dict):
        self._tables = tables
        self._table = ""
        self._filters: list[tuple[str, str, object]] = []
        self._order_col = None
        self._order_desc = False
        self._limit_n = None

    def table(self, name: str):
        self._table = name
        self._filters = []
        self._order_col = None
        self._order_desc = False
        self._limit_n = None
        return self

    def select(self, *a, **kw):
        return self

    def eq(self, col, val):
        self._filters.append(("eq", col, val))
        return self

    @property
    def not_(self):
        return NotProxy(self)

    def is_(self, col, val):
        self._filters.append(("is_null_check", col, val))
        return self

    def order(self, col, desc=False):
        self._order_col = col
        self._order_desc = desc
        return self

    def limit(self, n):
        self._limit_n = n
        return self

    def _apply_filters(self, rows: list) -> list:
        filtered = rows
        for op, col, val in self._filters:
            if op == "eq":
                filtered = [r for r in filtered if r.get(col) == val]
            elif op == "is_null_check" and val == "null":
                filtered = [
                    r
                    for r in filtered
                    if isinstance(r.get("users"), dict) and r["users"].get(col) is not None
                ]
            elif op == "not_is_null" and val == "null":
                col_name = col.split(".")[-1] if "." in col else col
                filtered = [
                    r
                    for r in filtered
                    if isinstance(r.get("users"), dict) and r["users"].get(col_name) is not None
                ]
        return filtered

    def execute(self):
        result = MagicMock()
        rows = self._tables.get(self._table, [])
        filtered = self._apply_filters(rows)

        if self._order_col and filtered:
            filtered = sorted(
                filtered,
                key=lambda r: r.get(self._order_col) or "",
                reverse=self._order_desc,
            )
        if self._limit_n is not None:
            filtered = filtered[: self._limit_n]

        if "count" in (self._tables.get("_select", "") or ""):
            pass

        # count="exact" heuristic: select with id only and eq filter
        if self._table in ("referral_clicks", "users") and len(self._filters) == 1:
            result.count = len(filtered)
            result.data = filtered
            return result

        result.count = len(filtered)
        result.data = filtered
        return result


def _supabase(tables: dict) -> MagicMock:
    client = MagicMock()
    client.table.side_effect = lambda name: TableQuery(tables).table(name)
    return client


USER_ID = "11111111-1111-1111-1111-111111111111"


def test_build_referral_dashboard_aggregates_stats():
    tables = {
        "users": [
            {
                "id": USER_ID,
                "referral_code": "ABC12345",
                "referral_match_bonus": 10,
                "referred_by_user_id": None,
            },
            {"id": "u2", "referred_by_user_id": USER_ID},
            {"id": "u3", "referred_by_user_id": USER_ID},
        ],
        "referral_clicks": [
            {"id": "c1", "referrer_user_id": USER_ID},
            {"id": "c2", "referrer_user_id": USER_ID},
        ],
        "referral_events": [
            {
                "referrer_user_id": USER_ID,
                "referred_user_id": "u2",
                "status": "rewarded",
                "users": {"first_payment_at": "2026-01-01T00:00:00Z"},
            },
        ],
        "referral_rewards": [
            {
                "id": "rw1",
                "user_id": USER_ID,
                "reward_type": "matches",
                "reward_value": 2,
                "milestone_count": 1,
                "status": "credited",
                "earned_at": "2026-06-01T00:00:00Z",
            }
        ],
        "referral_config": [
            {
                "reward_type": "matches",
                "required_count": 10,
                "reward_value": 2,
                "is_active": True,
            },
            {
                "reward_type": "cash",
                "required_count": 5,
                "reward_value": 5000,
                "is_active": True,
            },
        ],
    }
    supabase = _supabase(tables)
    dash = build_referral_dashboard(USER_ID, supabase)

    assert dash.referral_code == "ABC12345"
    assert dash.trackable_invite_path == "/referrals/click/ABC12345"
    assert dash.clicks_count == 2
    assert dash.signups_count == 2
    assert dash.qualified_count == 1
    assert dash.referral_match_bonus == 10
    assert len(dash.rewards) == 1
    assert len(dash.milestones) == 2
    assert dash.milestones[0].progress_pct == 20
