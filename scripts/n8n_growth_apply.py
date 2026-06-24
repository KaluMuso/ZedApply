#!/usr/bin/env python3
"""
Apply growth-audit n8n changes to production via REST API.

Requires:
  export N8N_HOST="https://automation.vergeo.company"
  export N8N_API_KEY="..."   # n8n Settings → n8n API

Usage:
  python scripts/n8n_growth_apply.py --dry-run   # preview
  python scripts/n8n_growth_apply.py --apply     # execute
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

N8N_HOST = os.environ.get("N8N_HOST", "https://automation.vergeo.company").rstrip("/")
N8N_API_KEY = os.environ.get("N8N_API_KEY")
REPO_N8N = Path(__file__).resolve().parent.parent / "infra" / "n8n"

# Workflows to deactivate (duplicate/orphan digests)
DEACTIVATE_IDS = {
    "MW5KETbBdrAOk04y": "Notification Digest (Every 24h) — legacy duplicate",
    "XAmpEqMqahFa6uOI": "Daily Match Digest — orphan",
    "9szi5Hx0EGCrDo8P": "Deep Enrich Cron — redundant with post-ingest",
    "Gun5al1RkCKPSlfW": "Duplicate Supabase Heartbeat",
}

# Workflows to update (existing IDs in repo meta)
UPDATE_FILES = {
    "daily_digest_dual_channel.json": "j6U2CDRZi0FI5G32",
}

# New workflows to import + activate
IMPORT_FILES = [
    "weekly_digest_dual_channel.json",
    "growth_insights_content_daily.json",
    "user_retention_daily.json",
    "referral_weekly_digest.json",
]


def _headers() -> dict[str, str]:
    if not N8N_API_KEY:
        print("ERROR: N8N_API_KEY is required.", file=sys.stderr)
        sys.exit(1)
    return {
        "X-N8N-Api-Key": N8N_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _request(method: str, path: str, body: dict | None = None) -> Any:
    url = f"{N8N_HOST}/api/v1{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=_headers(), method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {method} {path}: {detail}") from exc


def list_workflows() -> list[dict[str, Any]]:
    result = _request("GET", "/workflows?limit=250")
    if isinstance(result, dict):
        return result.get("data") or []
    return result if isinstance(result, list) else []


def set_active(workflow_id: str, active: bool, *, dry_run: bool) -> None:
    action = "activate" if active else "deactivate"
    if dry_run:
        print(f"  [dry-run] would {action} {workflow_id}")
        return
    # n8n v1 API: PATCH workflow with active flag
    _request("PATCH", f"/workflows/{workflow_id}", {"active": active})
    print(f"  ✓ {action}d {workflow_id}")


def load_workflow_json(filename: str) -> dict[str, Any]:
    path = REPO_N8N / filename
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def workflow_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Strip repo-only meta; keep n8n-expected fields."""
    payload = {
        "name": data["name"],
        "nodes": data["nodes"],
        "connections": data["connections"],
        "settings": data.get("settings", {}),
    }
    if "staticData" in data:
        payload["staticData"] = data["staticData"]
    return payload


def update_workflow(workflow_id: str, filename: str, *, dry_run: bool) -> None:
    data = load_workflow_json(filename)
    if dry_run:
        print(f"  [dry-run] would update {workflow_id} from {filename}")
        return
    existing = _request("GET", f"/workflows/{workflow_id}")
    payload = workflow_payload(data)
    payload["name"] = existing.get("name") or payload["name"]
    _request("PUT", f"/workflows/{workflow_id}", payload)
    print(f"  ✓ updated {workflow_id} ({filename})")


def import_workflow(filename: str, *, dry_run: bool, activate: bool = True) -> str | None:
    data = load_workflow_json(filename)
    wf_id = data.get("meta", {}).get("n8nWorkflowId")
    payload = workflow_payload(data)
    payload["active"] = activate

    if dry_run:
        print(f"  [dry-run] would import {filename}" + (f" (id={wf_id})" if wf_id else " (create new)"))
        return wf_id

    if wf_id:
        try:
            _request("GET", f"/workflows/{wf_id}")
            _request("PUT", f"/workflows/{wf_id}", payload)
            if activate:
                set_active(wf_id, True, dry_run=False)
            print(f"  ✓ updated+activated {filename} → {wf_id}")
            return wf_id
        except RuntimeError as exc:
            if "404" not in str(exc):
                raise

    created = _request("POST", "/workflows", payload)
    new_id = created.get("id")
    if new_id and activate:
        set_active(new_id, True, dry_run=False)
    print(f"  ✓ created {filename} → {new_id}")
    return new_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply growth n8n workflow changes")
    parser.add_argument("--dry-run", action="store_true", help="Preview only")
    parser.add_argument("--apply", action="store_true", help="Execute changes")
    parser.add_argument("--list", action="store_true", help="List workflows and exit")
    args = parser.parse_args()

    if args.list:
        for wf in list_workflows():
            status = "ACTIVE" if wf.get("active") else "inactive"
            print(f"{wf.get('id')}\t{status}\t{wf.get('name')}")
        return

    if not args.dry_run and not args.apply:
        parser.error("Specify --dry-run or --apply")

    dry_run = args.dry_run
    print(f"Target: {N8N_HOST}  mode={'dry-run' if dry_run else 'APPLY'}\n")

    print("1. Deactivate duplicate/legacy workflows")
    live = {wf["id"]: wf for wf in list_workflows()} if not dry_run else {}
    for wf_id, reason in DEACTIVATE_IDS.items():
        print(f"  {wf_id}: {reason}")
        if dry_run:
            set_active(wf_id, False, dry_run=True)
        elif wf_id in live and live[wf_id].get("active"):
            set_active(wf_id, False, dry_run=False)
        elif wf_id in live:
            print(f"    (already inactive)")
        else:
            print(f"    (not found — skip)")

    print("\n2. Update canonical daily digest (timezone fix)")
    for filename, wf_id in UPDATE_FILES.items():
        update_workflow(wf_id, filename, dry_run=dry_run)
        if not dry_run:
            set_active(wf_id, True, dry_run=False)

    print("\n3. Import + activate new growth workflows")
    for filename in IMPORT_FILES:
        import_workflow(filename, dry_run=dry_run, activate=True)

    print("\nDone.")


if __name__ == "__main__":
    main()
