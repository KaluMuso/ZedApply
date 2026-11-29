"""Tiny filter-ignoring Supabase fake that records writes (comms-safety tests)."""
from __future__ import annotations

from types import SimpleNamespace


class Q:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self._count = False
        self._limit = None
        self._op = None
        self._payload = None
        self._single = False

    def select(self, *_a, **kw):
        self._count = kw.get("count") == "exact"
        return self

    def _chain(self, *_a, **_k):
        return self

    eq = neq = gte = lte = lt = in_ = is_ = order = range = _chain

    def single(self):
        self._single = True
        return self

    @property
    def not_(self):
        return self

    def limit(self, n):
        self._limit = n
        return self

    def insert(self, payload):
        self._op, self._payload = "insert", payload
        return self

    upsert = lambda self, payload, **_k: self.insert(payload)  # noqa: E731

    def update(self, payload):
        self._op, self._payload = "update", payload
        return self

    def execute(self):
        rows = self.db.tables.setdefault(self.name, [])
        if self._op == "insert":
            new = self._payload if isinstance(self._payload, list) else [self._payload]
            for r in new:
                r = dict(r)
                r.setdefault("id", f"{self.name}-{len(rows) + 1}")
                rows.append(r)
            self.db.writes.append((self.name, "insert", self._payload))
            return SimpleNamespace(data=new, count=None)
        if self._op == "update":
            self.db.writes.append((self.name, "update", self._payload))
            for r in rows:
                r.update(self._payload)
            return SimpleNamespace(data=rows, count=None)
        data = rows[: self._limit] if self._limit else list(rows)
        count = self.db.counts.get(self.name, len(rows)) if self._count else None
        if self._single:
            data = data[0] if data else None
        return SimpleNamespace(data=data, count=count)


class DB:
    def __init__(self, tables=None, counts=None):
        self.tables = {k: [dict(r) for r in v] for k, v in (tables or {}).items()}
        self.counts = counts or {}
        self.writes = []

    def table(self, name):
        return Q(self, name)

    def written(self, table, op=None):
        return [p for t, o, p in self.writes if t == table and (op is None or o == op)]
