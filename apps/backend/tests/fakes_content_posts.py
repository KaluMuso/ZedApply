"""Stateful content_posts fake with real filter semantics.

Unlike conftest.FakeSupabaseQuery (which ignores eq filters), this fake
applies every eq() filter on update(), so compare-and-swap claims behave
like PostgREST: the update returns only the rows it actually matched.
``stale_select=True`` serves selects from a snapshot frozen at construction,
simulating two racers that both read the row before either one wrote —
the TOCTOU window the platform CAS must close.
"""
from unittest.mock import MagicMock


class FakeContentPostsClient:
    def __init__(self, rows, stale_select=False):
        self.rows = rows
        self.stale_select = stale_select
        self._snapshot = [
            dict(r, metadata=dict(r.get("metadata") or {})) for r in rows
        ]

    def table(self, name):
        if name != "content_posts":
            return MagicMock()
        return _Query(self)

    def rpc(self, name, params=None):
        assert name == "merge_content_post_metadata", name
        return _MergeRpc(self, params or {})


class _MergeRpc:
    """Mirrors migration 170: metadata = metadata || patch."""

    def __init__(self, client, params):
        self._client = client
        self._params = params

    def execute(self):
        merged = {}
        for row in self._client.rows:
            if str(row.get("id")) == str(self._params.get("p_post_id")):
                merged = dict(row.get("metadata") or {})
                merged.update(self._params.get("p_patch") or {})
                row["metadata"] = merged
        result = MagicMock()
        result.data = [merged]
        return result


class _Query:
    def __init__(self, client):
        self._client = client
        self._filters = []
        self._action = "select"
        self._payload = None

    def select(self, *a, **kw):
        return self

    def update(self, payload):
        self._action = "update"
        self._payload = payload
        return self

    def eq(self, col, val):
        self._filters.append((col, val))
        return self

    def order(self, *a, **kw):
        return self

    def limit(self, *a):
        return self

    def _matches(self, row):
        return all(row.get(c) == v for c, v in self._filters)

    def execute(self):
        result = MagicMock()
        if self._action == "update":
            matched = [r for r in self._client.rows if self._matches(r)]
            for r in matched:
                r.update(self._payload)
            result.data = [dict(r) for r in matched]
        else:
            source = (
                self._client._snapshot
                if self._client.stale_select
                else self._client.rows
            )
            result.data = [dict(r) for r in source if self._matches(r)]
        return result
