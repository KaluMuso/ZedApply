"""Tests for scripts/ci_openapi_route_guard.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from ci_openapi_route_guard import (
    RouteOp,
    _human_report,
    _load_allowlist,
    _normalize_path,
    check,
)

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_normalize_path_adds_api_v1_prefix() -> None:
    assert _normalize_path("/health") == "/api/v1/health"
    assert _normalize_path("/api/v1/health") == "/api/v1/health"


def test_allowlist_parses_entries(tmp_path: Path) -> None:
    allowlist = tmp_path / "allow.yml"
    allowlist.write_text(
        yaml.dump(
            {
                "allow_missing": [
                    {"method": "GET", "path": "/api/v1/test-error"},
                    "POST /admin/debug",
                ]
            }
        ),
        encoding="utf-8",
    )
    allowed = _load_allowlist(allowlist)
    assert ("GET", "/api/v1/test-error") in allowed
    assert ("POST", "/api/v1/admin/debug") in allowed


def test_human_report_ok() -> None:
    assert _human_report([], []) == "openapi-route-guard: OK"


def test_human_report_missing() -> None:
    text = _human_report([RouteOp("POST", "/api/v1/jobs/ingest")], [])
    assert "missing" in text
    assert "/jobs/ingest" in text


def test_live_openapi_parity() -> None:
    """Production contract: docs/openapi.yaml covers all FastAPI routes."""
    missing, extra = check(
        REPO_ROOT / "docs" / "openapi.yaml",
        REPO_ROOT / "scripts" / "ci_openapi_route_guard_allowlist.yml",
    )
    assert not missing, _human_report(missing, extra)


def test_json_output_shape(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    openapi = tmp_path / "openapi.yaml"
    openapi.write_text(
        """
openapi: 3.1.0
paths:
  /health:
    get:
      responses:
        '200':
          description: ok
""".strip(),
        encoding="utf-8",
    )
    allowlist = tmp_path / "allow.yml"
    allowlist.write_text("allow_missing: []\n", encoding="utf-8")

    monkeypatch.setattr(
        "ci_openapi_route_guard.load_fastapi_routes",
        lambda: {("GET", "/api/v1/health"), ("GET", "/api/v1/test-error")},
    )
    missing, extra = check(openapi, allowlist)
    payload = {
        "ok": not missing,
        "missing": [{"method": o.method, "path": o.path} for o in missing],
        "extra": [],
    }
    assert payload["ok"] is False
    assert json.dumps(payload)
