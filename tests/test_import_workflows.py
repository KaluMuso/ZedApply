"""Unit tests for infra/n8n/import_workflows.py (stdlib only, mocked HTTP)."""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "infra" / "n8n" / "import_workflows.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("import_workflows", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    def __init__(self, status: int, payload: object) -> None:
        self.status = status
        self._payload = payload

    def read(self) -> bytes:
        if self._payload is None:
            return b""
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class ImportWorkflowsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.module = _load_module()
        self.env_patch = mock.patch.dict(
            os.environ,
            {
                "N8N_URL": "https://n8n.example.test",
                "N8N_API_KEY": "test-key",
                "N8N_TIMEOUT_S": "30",
            },
            clear=False,
        )
        self.env_patch.start()

    def tearDown(self) -> None:
        self.env_patch.stop()

    def _workflow_file(self, tmpdir: str, name: str = "demo-workflow", activate: bool = False) -> Path:
        payload = {
            "name": name,
            "nodes": [{"id": "n1", "name": "Start", "type": "n8n-nodes-base.start", "parameters": {}}],
            "connections": {},
            "settings": {"executionOrder": "v1"},
        }
        if activate:
            payload["active_on_import"] = True
        path = Path(tmpdir) / "demo.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_existing_workflow_uses_patch_not_post(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            workflow_path = self._workflow_file(tmpdir)
            methods: list[str] = []
            urls: list[str] = []

            def fake_urlopen(request, timeout=60):
                url = request.full_url
                method = request.get_method()
                methods.append(method)
                urls.append(url)
                if method == "GET" and "/rest/workflows" in url:
                    return FakeResponse(
                        200,
                        {"data": [{"id": "wf-existing", "name": "demo-workflow"}], "nextCursor": None},
                    )
                if method == "PATCH" and url.endswith("/rest/workflows/wf-existing"):
                    return FakeResponse(200, {"id": "wf-existing"})
                raise AssertionError(f"unexpected request: {method} {url}")

            client = self.module.N8nClient("https://n8n.example.test", "test-key", 30)
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                counts = self.module.sync_workflows(client, Path(tmpdir))

            self.assertEqual(counts["updated"], 1)
            self.assertEqual(counts["imported"], 0)
            self.assertIn("PATCH", methods)
            create_calls = [
                url for method, url in zip(methods, urls, strict=True)
                if method == "POST" and url.endswith("/rest/workflows")
            ]
            self.assertEqual(create_calls, [])

    def test_http_500_exits_non_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            self._workflow_file(tmpdir)

            def fake_urlopen(request, timeout=60):
                raise urllib.error.HTTPError(
                    request.full_url,
                    500,
                    "server error",
                    hdrs=None,
                    fp=io.BytesIO(b"boom"),
                )

            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                exit_code = self.module.main()

            self.assertEqual(exit_code, 1)

    def test_active_on_import_calls_activate(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            self._workflow_file(tmpdir, activate=True)
            activate_calls = 0

            def fake_urlopen(request, timeout=60):
                nonlocal activate_calls
                method = request.get_method()
                url = request.full_url
                if method == "GET" and "/rest/workflows" in url:
                    return FakeResponse(200, {"data": [], "nextCursor": None})
                if method == "POST" and url.endswith("/rest/workflows"):
                    return FakeResponse(200, {"id": "wf-new"})
                if method == "POST" and url.endswith("/rest/workflows/wf-new/activate"):
                    activate_calls += 1
                    return FakeResponse(200, {"id": "wf-new", "active": True})
                raise AssertionError(f"unexpected request: {method} {url}")

            client = self.module.N8nClient("https://n8n.example.test", "test-key", 30)
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                counts = self.module.sync_workflows(client, Path(tmpdir))

            self.assertEqual(activate_calls, 1)
            self.assertEqual(counts["imported"], 1)
            self.assertEqual(counts["activated"], 1)


if __name__ == "__main__":
    unittest.main()
