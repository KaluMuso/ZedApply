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


def test_unmatched_workflow_skipped_not_created(tmp_path: Path) -> None:
    # Update-only: a name with no live match must be skipped, never created —
    # creating on a name-miss produced duplicate live workflows.
    _write(tmp_path, "Brand New WF")
    client = RecordingClient()
    counts = iw.sync_workflows(client, tmp_path)

    assert not any(
        c[0] == "POST" and c[1] == "/api/v1/workflows" for c in client.calls
    ), "must not create workflows on a name-miss"
    assert not any(c[0] == "PUT" for c in client.calls)
    assert counts["skipped"] == 1
    assert counts["imported"] == 0


def test_request_wraps_persistent_timeout_as_syncerror() -> None:
    # A persistent read timeout must become a catchable N8nSyncError (after
    # retries), not an uncaught crash that aborts the whole sync run.
    import pytest
    from unittest.mock import patch

    client = iw.N8nClient("https://n8n.example", "k", 1)
    with patch.object(iw.time, "sleep"), patch.object(
        iw.urllib.request, "urlopen", side_effect=TimeoutError("read timed out")
    ):
        with pytest.raises(iw.N8nSyncError):
            client.request("GET", "/api/v1/workflows")


def test_request_retries_transient_timeout_then_succeeds() -> None:
    # Two timeouts then a good response -> request recovers instead of failing.
    from unittest.mock import MagicMock, patch

    def _ok_response():
        resp = MagicMock()
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        resp.read.return_value = b'{"data": [], "nextCursor": null}'
        return resp

    calls = {"n": 0}

    def _flaky(req, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise TimeoutError("read timed out")
        return _ok_response()

    client = iw.N8nClient("https://n8n.example", "k", 1)
    with patch.object(iw.time, "sleep"), patch.object(
        iw.urllib.request, "urlopen", side_effect=_flaky
    ):
        result = client.request("GET", "/api/v1/workflows")
    assert result == {"data": [], "nextCursor": None}
    assert calls["n"] == 3


def test_one_bad_workflow_does_not_abort_others(tmp_path: Path) -> None:
    # If a per-file call fails, the loop counts an error and continues.
    _write(tmp_path, "Existing WF")
    _write(tmp_path, "Existing WF 2")

    class FlakyClient(RecordingClient):
        def request(self, method, path, body=None):
            if method == "GET":
                return {
                    "data": [
                        {"id": "w1", "name": "Existing WF"},
                        {"id": "w2", "name": "Existing WF 2"},
                    ],
                    "nextCursor": None,
                }
            if method == "PUT" and path == "/api/v1/workflows/w1":
                raise iw.N8nSyncError("simulated timeout")
            return None

    counts = iw.sync_workflows(FlakyClient(), tmp_path)
    assert counts["errors"] == 1
    assert counts["updated"] == 1


def test_clean_settings_strips_disallowed_keys() -> None:
    cleaned = iw._clean_settings(
        {"executionOrder": "v1", "binaryMode": "separate", "availableInMCP": True}
    )
    assert cleaned == {"executionOrder": "v1"}


def test_update_payload_sanitizes_settings() -> None:
    payload = iw._update_payload(
        {
            "name": "W",
            "nodes": [],
            "connections": {},
            "settings": {"timezone": "Africa/Lusaka", "binaryMode": "separate"},
        }
    )
    assert payload["settings"] == {"timezone": "Africa/Lusaka"}


def test_list_skips_archived_rows(tmp_path: Path) -> None:
    _write(tmp_path, "Shared Name")

    class ArchivedTwinClient(RecordingClient):
        def request(self, method, path, body=None):
            self.calls.append((method, path, body))
            if method == "GET":
                # Archived row first, active twin second (same name).
                return {
                    "data": [
                        {"id": "arch", "name": "Shared Name", "isArchived": True},
                        {"id": "live", "name": "Shared Name"},
                    ],
                    "nextCursor": None,
                }
            return None

    client = ArchivedTwinClient()
    iw.sync_workflows(client, tmp_path)
    puts = [c for c in client.calls if c[0] == "PUT"]
    assert puts and puts[0][1] == "/api/v1/workflows/live"


def test_archived_update_error_counts_as_skip(tmp_path: Path) -> None:
    _write(tmp_path, "Existing WF")

    class ArchivedErrorClient(RecordingClient):
        def request(self, method, path, body=None):
            if method == "GET":
                return {"data": [{"id": "w1", "name": "Existing WF"}], "nextCursor": None}
            if method == "PUT":
                raise iw.N8nSyncError(
                    "PUT /api/v1/workflows/w1 failed with HTTP 400: "
                    '{"message":"Cannot update an archived workflow."}'
                )
            return None

    counts = iw.sync_workflows(ArchivedErrorClient(), tmp_path)
    assert counts["errors"] == 0
    assert counts["skipped"] == 1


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
