#!/usr/bin/env python3
"""CI guard: every FastAPI route must appear in docs/openapi.yaml.

Loads app.openapi() path/method inventory and diffs against the hand-maintained
spec. Fails when production routes ship without contract updates.

Allow-list: scripts/ci_openapi_route_guard_allowlist.yml
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import yaml  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore[assignment]

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OPENAPI = REPO_ROOT / "docs" / "openapi.yaml"
DEFAULT_ALLOWLIST = REPO_ROOT / "scripts" / "ci_openapi_route_guard_allowlist.yml"
HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options"})


@dataclass(frozen=True)
class RouteOp:
    method: str
    path: str

    def key(self) -> tuple[str, str]:
        return (self.method.upper(), self.path)


def _load_allowlist(path: Path) -> set[tuple[str, str]]:
    if not path.is_file():
        return set()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: set[tuple[str, str]] = set()
    for entry in raw.get("allow_missing", []) or []:
        if isinstance(entry, dict):
            method = str(entry.get("method", "GET")).upper()
            route_path = str(entry["path"])
            out.add((method, _normalize_path(route_path)))
        elif isinstance(entry, str):
            # "GET /test-error" or "/test-error" (defaults GET)
            parts = entry.strip().split(None, 1)
            if len(parts) == 2:
                out.add((parts[0].upper(), _normalize_path(parts[1])))
            else:
                out.add(("GET", _normalize_path(parts[0])))
    return out


def _normalize_path(path: str) -> str:
    """Canonical path with /api/v1 prefix for comparison."""
    if not path.startswith("/"):
        path = f"/{path}"
    if path.startswith("/api/v1"):
        return path.rstrip("/") or "/api/v1"
    return f"/api/v1{path}".rstrip("/") or "/api/v1"


def _strip_api_prefix(path: str) -> str:
    if path.startswith("/api/v1"):
        stripped = path[len("/api/v1") :]
        return stripped or "/"
    return path


def load_fastapi_routes() -> set[tuple[str, str]]:
    os.environ.setdefault("DEBUG", "true")
    os.environ.setdefault("JWT_SECRET", "ci-route-guard")
    os.environ.setdefault("SUPABASE_URL", "http://localhost")
    os.environ.setdefault("SUPABASE_KEY", "ci")
    os.environ.setdefault("GEMINI_API_KEY", "ci")

    backend_dir = REPO_ROOT / "apps" / "backend"
    sys.path.insert(0, str(backend_dir))
    from main import create_app  # noqa: WPS433

    app = create_app()
    out: set[tuple[str, str]] = set()
    for path, methods in app.openapi().get("paths", {}).items():
        norm = _normalize_path(path)
        for method in methods:
            if method in HTTP_METHODS:
                out.add((method.upper(), norm))
    return out


def load_yaml_routes(openapi_path: Path) -> set[tuple[str, str]]:
    if yaml is None:
        raise SystemExit("pyyaml not installed")
    raw = yaml.safe_load(openapi_path.read_text(encoding="utf-8"))
    out: set[tuple[str, str]] = set()
    for path, methods in (raw.get("paths") or {}).items():
        norm = _normalize_path(path)
        for method in methods:
            if method in HTTP_METHODS:
                out.add((method.upper(), norm))
    return out


def check(
    openapi_path: Path,
    allowlist_path: Path,
) -> tuple[list[RouteOp], list[RouteOp]]:
    """Return (missing_in_yaml, extra_in_yaml)."""
    allow = _load_allowlist(allowlist_path)
    fastapi_ops = load_fastapi_routes()
    yaml_ops = load_yaml_routes(openapi_path)

    missing: list[RouteOp] = []
    for method, path in sorted(fastapi_ops - yaml_ops):
        if (method, path) in allow:
            continue
        missing.append(RouteOp(method=method, path=path))

    extra: list[RouteOp] = []
    for method, path in sorted(yaml_ops - fastapi_ops):
        extra.append(RouteOp(method=method, path=path))

    return missing, extra


def _human_report(missing: list[RouteOp], extra: list[RouteOp]) -> str:
    if not missing and not extra:
        return "openapi-route-guard: OK"
    lines: list[str] = []
    if missing:
        lines.append(f"openapi-route-guard: {len(missing)} route(s) missing from docs/openapi.yaml")
        for op in missing:
            rel = _strip_api_prefix(op.path)
            lines.append(f"  {op.method:6} {rel}")
    if extra:
        lines.append(f"openapi-route-guard: {len(extra)} stale path(s) in docs/openapi.yaml")
        for op in extra:
            rel = _strip_api_prefix(op.path)
            lines.append(f"  {op.method:6} {rel}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="FastAPI route ↔ OpenAPI path guard")
    parser.add_argument("--openapi", default=str(DEFAULT_OPENAPI))
    parser.add_argument("--allowlist", default=str(DEFAULT_ALLOWLIST))
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--fail-on-extra",
        action="store_true",
        help="Also fail when openapi.yaml documents routes not in FastAPI",
    )
    args = parser.parse_args()

    missing, extra = check(Path(args.openapi), Path(args.allowlist))
    ok = not missing and (not extra or not args.fail_on_extra)

    if args.json:
        payload = {
            "ok": ok,
            "missing": [{"method": o.method, "path": _strip_api_prefix(o.path)} for o in missing],
            "extra": [{"method": o.method, "path": _strip_api_prefix(o.path)} for o in extra],
            "message": _human_report(missing, extra),
        }
        print(json.dumps(payload, indent=2))
    else:
        print(_human_report(missing, extra))

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
