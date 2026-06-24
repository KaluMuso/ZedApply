"""Dump FastAPI OpenAPI schema for diffing against docs/openapi.yaml.

Usage:
  cd apps/backend && DEBUG=true python dump_openapi.py > /tmp/fastapi-openapi.yaml

Do not blind-replace docs/openapi.yaml — the hand-maintained spec has richer
descriptions and RFC 7807 detail codes. Use for diffing only.
"""

from __future__ import annotations

import os
import sys

import yaml

# Ensure backend package imports resolve when run from apps/backend/
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("JWT_SECRET", "dump-openapi")
os.environ.setdefault("SUPABASE_URL", "http://localhost")
os.environ.setdefault("SUPABASE_KEY", "dump")
os.environ.setdefault("GEMINI_API_KEY", "dump")

from main import create_app  # noqa: E402

app = create_app()
schema = app.openapi()
out_path = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "openapi.generated.yaml")
with open(out_path, "w", encoding="utf-8") as handle:
    yaml.dump(schema, handle, sort_keys=False, allow_unicode=True)
print(f"Wrote {out_path}")
