#!/usr/bin/env python3
"""Import infra/n8n/*.json workflow exports into a live n8n instance."""

from __future__ import annotations

import glob
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

_MAX_ATTEMPTS = 3

N8N_DIR = Path(__file__).resolve().parent
REPO_ONLY_KEYS = frozenset(
    {
        "active_on_import",
        "meta",
        "_comment",
        "active",
        "id",
        "versionId",
        "tags",
        "createdAt",
        "updatedAt",
        "isArchived",
        "activeVersionId",
        "triggerCount",
    }
)


class N8nSyncError(Exception):
    """Raised when a workflow cannot be synced."""


def _env_required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise N8nSyncError(f"{name} environment variable is required")
    return value


def _timeout_s() -> int:
    raw = os.environ.get("N8N_TIMEOUT_S", "90").strip()
    try:
        return max(1, int(raw))
    except ValueError as exc:
        raise N8nSyncError("N8N_TIMEOUT_S must be an integer") from exc


class N8nClient:
    def __init__(self, base_url: str, api_key: str, timeout_s: int) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.headers = {
            "X-N8N-API-KEY": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
        last_exc: Exception | None = None
        for attempt in range(_MAX_ATTEMPTS):
            req = urllib.request.Request(
                url, data=data, headers=self.headers, method=method
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as response:
                    raw = response.read().decode("utf-8")
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as exc:
                # Deterministic (4xx/5xx body) — retrying won't help.
                detail = exc.read().decode("utf-8", errors="replace")
                raise N8nSyncError(
                    f"{method} {path} failed with HTTP {exc.code}: {detail}"
                ) from exc
            except OSError as exc:
                # Transient: timeout / connection reset (TimeoutError and
                # URLError both subclass OSError). The n8n box also runs the
                # backend + WAHA, so the workflows list occasionally stalls —
                # retry with backoff before surfacing a per-file error.
                last_exc = exc
                if attempt < _MAX_ATTEMPTS - 1:
                    time.sleep(2 * (attempt + 1))
        raise N8nSyncError(f"{method} {path} failed after retries: {last_exc}")

    def list_workflows_by_name(self) -> dict[str, str]:
        by_name: dict[str, str] = {}
        cursor: str | None = None
        while True:
            query: dict[str, str] = {"limit": "250"}
            if cursor:
                query["cursor"] = cursor
            payload = self.request("GET", f"/api/v1/workflows?{urllib.parse.urlencode(query)}")
            rows: list[dict[str, Any]]
            next_cursor: str | None = None
            if isinstance(payload, dict):
                rows = payload.get("data") or payload.get("workflows") or []
                next_cursor = payload.get("nextCursor")
            elif isinstance(payload, list):
                rows = payload
            else:
                rows = []
            for row in rows:
                # Archived workflows can't be updated (n8n 400s) and often
                # share a name with an active twin — skip them so the active
                # workflow wins the name match.
                if row.get("isArchived") or row.get("archived"):
                    continue
                name = row.get("name")
                workflow_id = row.get("id")
                if name and workflow_id and name not in by_name:
                    by_name[str(name)] = str(workflow_id)
            if not next_cursor:
                break
            cursor = str(next_cursor)
        return by_name

    def update_workflow(self, workflow_id: str, body: dict[str, Any]) -> None:
        self.request("PUT", f"/api/v1/workflows/{workflow_id}", body)

    def activate_workflow(self, workflow_id: str) -> None:
        self.request("POST", f"/api/v1/workflows/{workflow_id}/activate")


# The public API's settings schema is strict (additionalProperties: false).
# n8n's UI export sneaks in extra keys (binaryMode, availableInMCP, …) that a
# PUT rejects — keep only the documented, writable settings fields.
_ALLOWED_SETTINGS = frozenset(
    {
        "saveExecutionProgress",
        "saveManualExecutions",
        "saveDataErrorExecution",
        "saveDataSuccessExecution",
        "executionTimeout",
        "errorWorkflow",
        "timezone",
        "executionOrder",
    }
)


def _clean_settings(settings: Any) -> dict[str, Any]:
    if not isinstance(settings, dict):
        return {}
    return {k: v for k, v in settings.items() if k in _ALLOWED_SETTINGS}


def _update_payload(workflow: dict[str, Any]) -> dict[str, Any]:
    # PUT /api/v1/workflows/{id} requires the full object (name included) and
    # rejects the read-only `active` field — activation is a separate call.
    return {
        "name": workflow["name"],
        "nodes": workflow["nodes"],
        "connections": workflow["connections"],
        "settings": _clean_settings(workflow.get("settings", {})),
    }


def _load_workflow(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise N8nSyncError(f"{path.name}: root JSON must be an object")
    if "nodes" not in data or "connections" not in data:
        raise N8nSyncError(f"{path.name}: missing nodes or connections")
    return data


def sync_workflows(client: N8nClient, workflow_dir: Path = N8N_DIR) -> dict[str, int]:
    counts = {"imported": 0, "updated": 0, "activated": 0, "skipped": 0, "errors": 0}
    existing_by_name = client.list_workflows_by_name()
    json_files = sorted(glob.glob(str(workflow_dir / "*.json")))

    for file_path in json_files:
        filename = Path(file_path).name
        try:
            workflow = _load_workflow(Path(file_path))
            name = workflow.get("name")
            if not isinstance(name, str) or not name.strip():
                counts["skipped"] += 1
                print(f"[{filename}] skipped: missing name", file=sys.stderr)
                continue

            activate = workflow.get("active_on_import") is True
            existing_id = existing_by_name.get(name)
            if not existing_id:
                # Update-only: create is disabled. Repo export names don't all
                # match the live workflows (which are authored via the n8n UI /
                # MCP), so creating on a name-miss produced duplicate workflows.
                # Add genuinely-new workflows via the UI/MCP, not this sync.
                counts["skipped"] += 1
                print(
                    f"[{filename}] no live workflow named {name!r}; skipped "
                    "(create disabled to avoid duplicates)",
                    file=sys.stderr,
                )
                continue
            client.update_workflow(existing_id, _update_payload(workflow))
            counts["updated"] += 1
            if activate:
                client.activate_workflow(existing_id)
                counts["activated"] += 1
        except N8nSyncError as exc:
            # An archived live workflow that slipped through the list filter is
            # not an error we can fix from here — treat it as a skip.
            if "archived" in str(exc).lower():
                counts["skipped"] += 1
                print(f"[{filename}] skipped: target workflow is archived", file=sys.stderr)
            else:
                counts["errors"] += 1
                print(f"[{filename}] error: {exc}", file=sys.stderr)

    return counts


def main() -> int:
    try:
        base_url = _env_required("N8N_URL")
        api_key = _env_required("N8N_API_KEY")
        timeout_s = _timeout_s()
        client = N8nClient(base_url, api_key, timeout_s)
        counts = sync_workflows(client)
    except N8nSyncError as exc:
        print("n8n sync: imported=0 updated=0 activated=0 skipped=0 errors=1", file=sys.stderr)
        print(f"fatal: {exc}", file=sys.stderr)
        return 1

    print(
        "n8n sync: "
        f"imported={counts['imported']} "
        f"updated={counts['updated']} "
        f"activated={counts['activated']} "
        f"skipped={counts['skipped']} "
        f"errors={counts['errors']}"
    )
    return 1 if counts["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
