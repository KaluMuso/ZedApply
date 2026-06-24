#!/usr/bin/env python3
"""Merge missing FastAPI routes into docs/openapi.yaml (additive, preserves formatting).

Usage:
  python scripts/backfill_openapi_paths.py           # dry-run
  python scripts/backfill_openapi_paths.py --write   # append missing paths + schemas
"""

from __future__ import annotations

import argparse
import copy
import os
import sys
from io import StringIO
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
OPENAPI_PATH = REPO_ROOT / "docs" / "openapi.yaml"
PATHS_MARKER = "\npaths:\n"
HTTP_METHODS = frozenset({"get", "post", "put", "patch", "delete", "head", "options"})


def _normalize_path(path: str) -> str:
    if path.startswith("/api/v1"):
        stripped = path[len("/api/v1") :]
        return stripped or "/"
    return path if path.startswith("/") else f"/{path}"


def _collect_refs(node: object, refs: set[str]) -> None:
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            refs.add(ref.split("/")[-1])
        for value in node.values():
            _collect_refs(value, refs)
    elif isinstance(node, list):
        for item in node:
            _collect_refs(item, refs)


def _load_fastapi_spec() -> dict:
    os.environ.setdefault("DEBUG", "true")
    os.environ.setdefault("JWT_SECRET", "backfill")
    os.environ.setdefault("SUPABASE_URL", "http://localhost")
    os.environ.setdefault("SUPABASE_KEY", "backfill")
    os.environ.setdefault("GEMINI_API_KEY", "backfill")
    sys.path.insert(0, str(REPO_ROOT / "apps" / "backend"))
    from main import create_app  # noqa: WPS433

    return create_app().openapi()


def _dump_block(data: dict, indent: int = 2) -> str:
    stream = StringIO()
    yaml.dump(
        data,
        stream,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=120,
        indent=indent,
    )
    return stream.getvalue()


def backfill(write: bool) -> int:
    text = OPENAPI_PATH.read_text(encoding="utf-8")
    doc = yaml.safe_load(text)
    fastapi_spec = _load_fastapi_spec()

    doc_paths = doc.get("paths") or {}
    doc_schemas = (doc.get("components") or {}).get("schemas") or {}
    fastapi_schemas = (fastapi_spec.get("components") or {}).get("schemas") or {}

    yaml_ops: set[tuple[str, str]] = set()
    for path, methods in doc_paths.items():
        for method in methods:
            if method in HTTP_METHODS:
                yaml_ops.add((method.upper(), path))

    new_paths: dict = {}
    schema_names: set[str] = set()

    for fpath, methods in fastapi_spec.get("paths", {}).items():
        rel_path = _normalize_path(fpath)
        path_entry: dict = {}
        for method, operation in methods.items():
            if method not in HTTP_METHODS:
                continue
            if (method.upper(), rel_path) in yaml_ops:
                continue
            path_entry[method] = copy.deepcopy(operation)
            refs: set[str] = set()
            _collect_refs(operation, refs)
            schema_names.update(refs)
        if path_entry:
            new_paths[rel_path] = path_entry

    new_schemas: dict = {}
    for name in sorted(schema_names):
        if name not in doc_schemas and name in fastapi_schemas:
            new_schemas[name] = copy.deepcopy(fastapi_schemas[name])

    print(f"Missing operations: {sum(len(v) for v in new_paths.values())} across {len(new_paths)} paths")
    print(f"Missing schemas: {len(new_schemas)}")
    for rel_path in sorted(new_paths):
        for method in sorted(new_paths[rel_path]):
            print(f"  + {method.upper():6} {rel_path}")

    if not write:
        print("(dry-run — pass --write to apply)")
        return 0

    if not new_paths and not new_schemas:
        print("Nothing to add.")
        return 0

    updated = text
    if new_schemas:
        schema_block = _dump_block(new_schemas, indent=2)
        indented = "\n".join(
            f"    {line}" if line.strip() else line for line in schema_block.splitlines()
        )
        if PATHS_MARKER not in updated:
            raise SystemExit("Could not find paths: marker in openapi.yaml")
        updated = updated.replace(PATHS_MARKER, f"\n{indented}{PATHS_MARKER}", 1)

    if new_paths:
        path_block = _dump_block(new_paths, indent=2)
        indented_paths = "\n".join(
            f"  {line}" if line.strip() else line for line in path_block.splitlines()
        )
        if not updated.endswith("\n"):
            updated += "\n"
        updated += f"\n# --- Stage 4 backfill (auto-generated from FastAPI) ---\n{indented_paths}"

    OPENAPI_PATH.write_text(updated, encoding="utf-8")
    print(f"Appended to {OPENAPI_PATH}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    return backfill(write=args.write)


if __name__ == "__main__":
    raise SystemExit(main())
