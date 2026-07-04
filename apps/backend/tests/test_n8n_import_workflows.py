"""Regression tests for infra/n8n/import_workflows.py.

The CI importer must talk to n8n's PUBLIC API (/api/v1/, authenticated by the
X-N8N-API-KEY header). It previously hit the internal /rest/ API, which only
accepts a browser session cookie and 401'd every run. These tests pin the
endpoint paths and methods so that regression can't come back.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_IMPORT_PATH = (
    Path(__file__).resolve().parents[3] / "infra" / "n8n" / "import_workflows.py"
)
_spec = importlib.util.spec_from_file_location("import_workflows", _IMPORT_PATH)
iw = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(iw)


class RecordingClient(iw.N8nClient):
    """N8nClient whose request() records calls instead of hitting the network."""

    def __init__(self) -> None:
        super().__init__("https://n8n.example", "test-key", 5)
        self.calls: list[tuple[str, str, dict | None]] = []
        self._created = 0

    def request(self, method, path, body=None):  # type: ignore[override]
        self.calls.append((method, path, body))
        if method == "GET" and path.startswith("/api/v1/workflows"):
            return {"data": [{"id": "w1", "name": "Existing WF"}], "nextCursor": None}
        if method == "POST" and path == "/api/v1/workflows":
            self._created += 1
            return {"id": f"new{self._created}"}
        return None


def _write(dir_path: Path, name: str, active_on_import: bool = False) -> None:
    body = {
        "name": name,
        "nodes": [{"name": "n", "type": "n8n-nodes-base.noOp", "position": [0, 0]}],
        "connections": {},
        "settings": {},
    }
    if active_on_import:
        body["active_on_import"] = True
    slug = name.lower().replace(" ", "_")
    (dir_path / f"{slug}.json").write_text(json.dumps(body), encoding="utf-8")


def test_uses_public_api_paths_never_rest(tmp_path: Path) -> None:
    _write(tmp_path, "Existing WF")  # matches list -> update
    client = RecordingClient()
    iw.sync_workflows(client, tmp_path)

    paths = [path for _, path, _ in client.calls]
    assert any(p.startswith("/api/v1/workflows") for p in paths)
    assert not any("/rest/" in p for p in paths), f"still hitting /rest/: {paths}"


def test_existing_workflow_updated_with_put_and_name(tmp_path: Path) -> None:
    _write(tmp_path, "Existing WF")
    client = RecordingClient()
    counts = iw.sync_workflows(client, tmp_path)

    put_calls = [c for c in client.calls if c[0] == "PUT"]
    assert put_calls, "expected a PUT update for the existing workflow"
    method, path, body = put_calls[0]
    assert path == "/api/v1/workflows/w1"
    assert body is not None and body.get("name") == "Existing WF"
    assert "active" not in body  # read-only on the public API
    assert counts["updated"] == 1


def test_new_workflow_created_with_post(tmp_path: Path) -> None:
    _write(tmp_path, "Brand New WF")
    client = RecordingClient()
    counts = iw.sync_workflows(client, tmp_path)

    assert any(c[0] == "POST" and c[1] == "/api/v1/workflows" for c in client.calls)
    assert counts["imported"] == 1


def test_active_on_import_activates_via_public_api(tmp_path: Path) -> None:
    _write(tmp_path, "Existing WF", active_on_import=True)
    client = RecordingClient()
    counts = iw.sync_workflows(client, tmp_path)

    activate = [c for c in client.calls if c[1].endswith("/activate")]
    assert activate, "expected an activate call"
    assert activate[0] == ("POST", "/api/v1/workflows/w1/activate", None)
    assert counts["activated"] == 1


def test_inactive_export_not_activated(tmp_path: Path) -> None:
    _write(tmp_path, "Existing WF", active_on_import=False)
    client = RecordingClient()
    iw.sync_workflows(client, tmp_path)
    assert not any(c[1].endswith("/activate") for c in client.calls)
