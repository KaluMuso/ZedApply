"""Minimal in-memory Supabase stand-in for the Black Friday campaign tests."""
from __future__ import annotations

import copy
import uuid
from types import SimpleNamespace

UNIQUE = {
    "plan_grants": ("campaign_key", "user_id"),
    "campaign_sends": ("campaign_key", "user_id", "channel"),
    "subscriptions": ("user_id",),
}


class _Q:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.filters, self.op, self.payload, self.rng = [], "select", None, None

    def select(self, *a, **k):
        return self

    def eq(self, k, v):
        self.filters.append((k, v))
        return self

    def limit(self, n):
        return self

    def range(self, a, b):
        self.rng = (a, b)
        return self

    def insert(self, row):
        self.op, self.payload = "insert", row
        return self

    def update(self, row):
        self.op, self.payload = "update", row
        return self

    def delete(self):
        self.op = "delete"
        return self

    def _match(self, r):
        return all(r.get(k) == v for k, v in self.filters)

    def execute(self):
        rows = self.db.tables.setdefault(self.name, [])
        if self.op == "insert":
            row = {"id": str(uuid.uuid4()), **copy.deepcopy(self.payload)}
            keys = UNIQUE.get(self.name)
            if keys and any(all(r.get(k) == row.get(k) for k in keys) for r in rows):
                raise RuntimeError(f"duplicate key on {self.name}")
            rows.append(row)
            return SimpleNamespace(data=[row], count=None)
        hit = [r for r in rows if self._match(r)]
        if self.op == "update":
            for r in hit:
                r.update(copy.deepcopy(self.payload))
            return SimpleNamespace(data=hit, count=None)
        if self.op == "delete":
            self.db.tables[self.name] = [r for r in rows if not self._match(r)]
            return SimpleNamespace(data=hit, count=None)
        if self.rng:
            hit = hit[self.rng[0]: self.rng[1] + 1]
        return SimpleNamespace(data=copy.deepcopy(hit), count=len(hit))


class FakeSB:
    def __init__(self, **tables):
        self.tables = {k: copy.deepcopy(v) for k, v in tables.items()}

    def table(self, name):
        return _Q(self, name)
