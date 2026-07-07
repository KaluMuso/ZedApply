"""Skills canonicalization review — queue, merge repoint, dismiss.

Covers GET /admin/skills/review-queue (trgm RPC + embedding fallback),
POST /admin/skills/{id}/merge (job_skills/user_skills repoint with
composite-PK dedup, alias write, canonical_of stamp), and
POST /admin/skills/{id}/dismiss.
"""
from __future__ import annotations

import copy
import os
import sys
from typing import Any
from uuid import uuid4

os.environ.setdefault("SUPABASE_URL", "https://fake.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "fake-service-key")
os.environ.setdefault("GEMINI_API_KEY", "fake-gemini-key")
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-testing-only")
os.environ.setdefault("INGEST_API_KEY", "test-ingest-key")

_BACKEND_ROOT = os.path.join(os.path.dirname(__file__), "..")
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

import pytest
from fastapi.testclient import TestClient
from jose import jwt


def _admin_token() -> str:
    return jwt.encode(
        {"sub": "admin-user-id"}, os.environ["JWT_SECRET"], algorithm="HS256"
    )


class _Result:
    def __init__(self, data: list | None = None, count: int | None = None):
        self.data = list(data or [])
        self.count = count


class _Query:
    def __init__(self, parent: "ReviewFakeSupabase", table: str):
        self._parent = parent
        self._table = table
        self._op = "select"
        self._payload: Any = None
        self._filters: list[tuple[str, str, Any]] = []
        self._order: tuple[str, bool] | None = None
        self._limit: int | None = None
        self._count_mode = False
        self._negate_next = False

    def select(self, *a, **kw):
        self._op = "select"
        if kw.get("count") == "exact":
            self._count_mode = True
        return self

    def insert(self, payload):
        self._op = "insert"
        self._payload = payload
        return self

    def upsert(self, payload, **kw):
        self._op = "upsert"
        self._payload = payload
        self._on_conflict = kw.get("on_conflict")
        return self

    def update(self, payload):
        self._op = "update"
        self._payload = payload
        return self

    def delete(self):
        self._op = "delete"
        return self

    @property
    def not_(self):
        self._negate_next = True
        return self

    def _add(self, op: str, col: str, val: Any):
        if self._negate_next:
            op = "not_" + op
            self._negate_next = False
        self._filters.append((op, col, val))
        return self

    def eq(self, col, val):
        return self._add("eq", col, val)

    def is_(self, col, val):
        return self._add("is", col, val)

    def in_(self, col, vals):
        return self._add("in", col, list(vals))

    def order(self, col, desc: bool = False):
        self._order = (col, desc)
        return self

    def limit(self, n: int):
        self._limit = n
        return self

    def execute(self):
        return self._parent._run(self)


class ReviewFakeSupabase:
    def __init__(self):
        self.tables: dict[str, list[dict]] = {
            "users": [
                {"id": "admin-user-id", "phone": "+260971234567", "role": "admin"}
            ],
            "skills": [],
            "skill_aliases": [],
            "job_skills": [],
            "user_skills": [],
            "skill_review_dismissals": [],
        }
        self.rpc_results: dict[str, Any] = {}

    def table(self, name: str):
        return _Query(self, name)

    def rpc(self, name: str, params: dict | None = None):
        result = self.rpc_results.get(name, RuntimeError(f"no rpc {name}"))

        class _Rpc:
            def execute(self_inner):
                if isinstance(result, Exception):
                    raise result
                return _Result(result)

        return _Rpc()

    @staticmethod
    def _match(row: dict, filters: list[tuple[str, str, Any]]) -> bool:
        for op, col, val in filters:
            cell = row.get(col)
            if op == "eq" and cell != val:
                return False
            if op == "is" and str(val).lower() == "null" and cell is not None:
                return False
            if op == "not_is" and str(val).lower() == "null" and cell is None:
                return False
            if op == "in" and cell not in val:
                return False
        return True

    def _run(self, q: _Query) -> _Result:
        rows = self.tables.setdefault(q._table, [])

        if q._op == "insert":
            payload = q._payload if isinstance(q._payload, list) else [q._payload]
            out = []
            for item in payload:
                row = copy.deepcopy(item)
                row.setdefault("id", str(uuid4()))
                rows.append(row)
                out.append(row)
            return _Result(out)

        if q._op == "upsert":
            row = copy.deepcopy(q._payload)
            key = getattr(q, "_on_conflict", None)
            if key:
                for existing in rows:
                    if existing.get(key) == row.get(key):
                        existing.update(row)
                        return _Result([existing])
            rows.append(row)
            return _Result([row])

        if q._op == "update":
            updated = []
            for row in rows:
                if self._match(row, q._filters):
                    row.update(q._payload)
                    updated.append(copy.deepcopy(row))
            return _Result(updated)

        if q._op == "delete":
            kept, deleted = [], []
            for row in rows:
                (deleted if self._match(row, q._filters) else kept).append(row)
            self.tables[q._table] = kept
            return _Result(deleted)

        matched = [r for r in rows if self._match(r, q._filters)]
        if q._order:
            col, desc = q._order
            matched.sort(key=lambda r: str(r.get(col) or ""), reverse=desc)
        if q._limit is not None:
            matched = matched[: q._limit]
        if q._count_mode:
            return _Result(matched, count=len(matched))
        return _Result(matched)


@pytest.fixture
def fake():
    return ReviewFakeSupabase()


@pytest.fixture
def client(fake):
    from main import app
    from app.core import deps

    app.dependency_overrides[deps.get_supabase] = lambda: fake
    with TestClient(app, headers={"Host": "api.zedapply.com"}) as c:
        yield c
    app.dependency_overrides.clear()


def _hdrs() -> dict[str, str]:
    return {"Authorization": f"Bearer {_admin_token()}"}


class TestReviewQueue:
    def test_requires_admin(self, client):
        r = client.get("/api/v1/admin/skills/review-queue")
        assert r.status_code in (401, 403)

    def test_uses_trgm_rpc_when_available(self, client, fake):
        cand, canon = str(uuid4()), str(uuid4())
        fake.rpc_results["skill_review_queue"] = [
            {
                "candidate_id": cand,
                "candidate_name": "postgres db",
                "suggested_id": canon,
                "suggested_name": "postgresql",
                "similarity": 0.62,
                "occurrences": 7,
            }
        ]
        r = client.get("/api/v1/admin/skills/review-queue", headers=_hdrs())
        assert r.status_code == 200
        rows = r.json()["suggestions"]
        assert len(rows) == 1
        assert rows[0]["candidate_id"] == cand
        assert rows[0]["suggested_name"] == "postgresql"
        assert rows[0]["similarity"] == pytest.approx(0.62)
        assert rows[0]["occurrences"] == 7
        assert rows[0]["method"] == "trgm"

    def test_falls_back_to_embeddings_when_rpc_missing(self, client, fake):
        # rpc raises (default) → embedding cosine path. Candidate is near
        # canon-a ([1,0]) and far from canon-b ([0,1]).
        cand, canon_a, canon_b = str(uuid4()), str(uuid4()), str(uuid4())
        fake.tables["skills"] = [
            {
                "id": cand,
                "name": "reactjs",
                "embedding": [0.9, 0.1],
                "canonical_of": None,
                "merged_at": None,
                "created_at": "2026-07-01T00:00:00Z",
            },
            {
                "id": canon_a,
                "name": "react",
                "embedding": [1.0, 0.0],
                "canonical_of": None,
                "merged_at": None,
                "created_at": "2026-01-01T00:00:00Z",
            },
            {
                "id": canon_b,
                "name": "vue",
                "embedding": [0.0, 1.0],
                "canonical_of": None,
                "merged_at": None,
                "created_at": "2026-01-02T00:00:00Z",
            },
        ]
        fake.tables["job_skills"] = [
            {"job_id": "j1", "skill_id": cand},
            {"job_id": "j2", "skill_id": cand},
        ]
        fake.tables["user_skills"] = [{"user_id": "u1", "skill_id": cand}]
        r = client.get("/api/v1/admin/skills/review-queue", headers=_hdrs())
        assert r.status_code == 200
        rows = r.json()["suggestions"]
        # vue ([0,1]) has no neighbour above the 0.75 cosine floor;
        # reactjs ↔ react (≈0.994) do. Assert on the reactjs candidate.
        by_cand = {row["candidate_id"]: row for row in rows}
        assert canon_b not in by_cand
        assert cand in by_cand
        assert by_cand[cand]["suggested_id"] == canon_a
        assert by_cand[cand]["similarity"] > 0.9
        assert by_cand[cand]["occurrences"] == 3  # 2 job_skills + 1 user_skills
        assert by_cand[cand]["method"] == "embedding"

    def test_fallback_excludes_dismissed_candidates(self, client, fake):
        cand, canon = str(uuid4()), str(uuid4())
        fake.tables["skills"] = [
            {
                "id": cand,
                "name": "reactjs",
                "embedding": [0.9, 0.1],
                "canonical_of": None,
                "merged_at": None,
                "created_at": "2026-07-01T00:00:00Z",
            },
            {
                "id": canon,
                "name": "react",
                "embedding": [1.0, 0.0],
                "canonical_of": None,
                "merged_at": None,
                "created_at": "2026-01-01T00:00:00Z",
            },
        ]
        fake.tables["skill_review_dismissals"] = [{"skill_id": cand}]
        r = client.get("/api/v1/admin/skills/review-queue", headers=_hdrs())
        assert r.status_code == 200
        assert all(
            row["candidate_id"] != cand for row in r.json()["suggestions"]
        )


class TestMerge:
    def _seed(self, fake) -> tuple[str, str]:
        cand, canon = str(uuid4()), str(uuid4())
        fake.tables["skills"] = [
            {"id": cand, "name": "MS Excel", "canonical_of": None, "merged_at": None},
            {"id": canon, "name": "microsoft excel", "canonical_of": None, "merged_at": None},
        ]
        # job-dup exists under BOTH skills → candidate row must be deleted,
        # not repointed (composite PK (job_id, skill_id) would collide).
        fake.tables["job_skills"] = [
            {"job_id": "job-dup", "skill_id": cand},
            {"job_id": "job-only", "skill_id": cand},
            {"job_id": "job-dup", "skill_id": canon},
        ]
        fake.tables["user_skills"] = [
            {"user_id": "user-dup", "skill_id": cand},
            {"user_id": "user-dup", "skill_id": canon},
        ]
        return cand, canon

    def test_merge_repoints_and_dedupes(self, client, fake):
        cand, canon = self._seed(fake)
        r = client.post(
            f"/api/v1/admin/skills/{cand}/merge",
            headers=_hdrs(),
            json={"into_id": canon},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["job_skills_moved"] == 1
        assert body["job_skills_deduped"] == 1
        assert body["user_skills_moved"] == 0
        assert body["user_skills_deduped"] == 1

        # No job_skills/user_skills rows reference the candidate anymore.
        assert all(r_["skill_id"] == canon for r_ in fake.tables["job_skills"])
        assert {r_["job_id"] for r_ in fake.tables["job_skills"]} == {
            "job-dup",
            "job-only",
        }
        assert len(fake.tables["job_skills"]) == 2  # no duplicated PK rows
        assert fake.tables["user_skills"] == [
            {"user_id": "user-dup", "skill_id": canon}
        ]

        # Candidate is marked merged + aliased to the canonical.
        cand_row = next(s for s in fake.tables["skills"] if s["id"] == cand)
        assert cand_row["canonical_of"] == canon
        assert cand_row["merged_at"] is not None
        assert fake.tables["skill_aliases"] == [
            {"alias": "ms excel", "skill_id": canon}
        ]

    def test_merge_unknown_candidate_404(self, client, fake):
        _, canon = self._seed(fake)
        r = client.post(
            f"/api/v1/admin/skills/{uuid4()}/merge",
            headers=_hdrs(),
            json={"into_id": canon},
        )
        assert r.status_code == 404

    def test_merge_into_self_422(self, client, fake):
        cand, _ = self._seed(fake)
        r = client.post(
            f"/api/v1/admin/skills/{cand}/merge",
            headers=_hdrs(),
            json={"into_id": cand},
        )
        assert r.status_code == 422

    def test_merge_into_already_merged_target_422(self, client, fake):
        cand, canon = self._seed(fake)
        for s in fake.tables["skills"]:
            if s["id"] == canon:
                s["merged_at"] = "2026-07-01T00:00:00Z"
                s["canonical_of"] = str(uuid4())
        r = client.post(
            f"/api/v1/admin/skills/{cand}/merge",
            headers=_hdrs(),
            json={"into_id": canon},
        )
        assert r.status_code == 422

    def test_merge_requires_admin(self, client, fake):
        cand, canon = self._seed(fake)
        r = client.post(
            f"/api/v1/admin/skills/{cand}/merge", json={"into_id": canon}
        )
        assert r.status_code in (401, 403)


class TestDismiss:
    def test_dismiss_records_skip(self, client, fake):
        cand = str(uuid4())
        fake.tables["skills"] = [
            {"id": cand, "name": "excel", "canonical_of": None, "merged_at": None}
        ]
        r = client.post(f"/api/v1/admin/skills/{cand}/dismiss", headers=_hdrs())
        assert r.status_code == 200
        assert r.json() == {"candidate_id": cand, "dismissed": True}
        assert fake.tables["skill_review_dismissals"][0]["skill_id"] == cand
        # merged_at stays NULL — the skill remains its own canonical.
        assert fake.tables["skills"][0]["merged_at"] is None

    def test_dismiss_idempotent(self, client, fake):
        cand = str(uuid4())
        fake.tables["skills"] = [
            {"id": cand, "name": "excel", "canonical_of": None, "merged_at": None}
        ]
        for _ in range(2):
            r = client.post(
                f"/api/v1/admin/skills/{cand}/dismiss", headers=_hdrs()
            )
            assert r.status_code == 200
        assert len(fake.tables["skill_review_dismissals"]) == 1

    def test_dismiss_unknown_404(self, client):
        r = client.post(f"/api/v1/admin/skills/{uuid4()}/dismiss", headers=_hdrs())
        assert r.status_code == 404
