"""Validate infra/n8n workflow JSON exports (Stage 3 audit fixes)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

N8N_DIR = Path(__file__).resolve().parents[3] / "infra" / "n8n"

# subscription_renewal_reminder_daily.json was deleted (deprecated duplicate);
# deep_enrich_cron_6h.json was re-enabled 2026-07-04 to drain the
# pending_enrich backlog (post-ingest enrich only covers new ingests);
# retention_engine_n8n.json duplicates user_retention_daily.json (live).
DEPRECATED_WORKFLOWS = {
    "notification_digest_every_24h.json",
    "daily_digest_workflow.json",
    "retention_engine_n8n.json",
}

CRON_HTTP_RETRY_FILES = {
    "scrape_targets_cron_hourly.json",
    "daily_digest_dual_channel.json",
    "match_cron_every_12h.json",
    "review_queue_alert_hourly.json",
    "heartbeat_workflow.json",
    "admin_notifications_dispatch.json",
    "nightly_match_batch_02_00.json",
    "subscription_renewal_reminder.json",
    "subscription_expiry_daily.json",
    "user_notifications_prune_weekly.json",
    "notification_digest_every_24h.json",
}


def _load_workflow(filename: str) -> dict:
    path = N8N_DIR / filename
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _all_workflow_files() -> list[str]:
    return sorted(path.name for path in N8N_DIR.glob("*.json"))


@pytest.mark.parametrize("filename", _all_workflow_files())
def test_workflow_json_parses(filename: str) -> None:
    data = _load_workflow(filename)
    assert isinstance(data, dict)
    assert "nodes" in data
    assert isinstance(data["nodes"], list)


def test_scrape_targets_uses_correct_endpoint_and_auth() -> None:
    data = _load_workflow("scrape_targets_cron_hourly.json")
    node_names = {node["name"] for node in data["nodes"]}
    assert "Load cron env" in node_names

    http_nodes = [
        node for node in data["nodes"] if node["type"] == "n8n-nodes-base.httpRequest"
    ]
    assert len(http_nodes) == 1
    params = http_nodes[0]["parameters"]
    assert "/api/v1/admin/scrape-targets/trigger" in params["url"]
    assert "/admin/scrape-targets/trigger" not in params["url"].replace(
        "/api/v1/admin/scrape-targets/trigger", ""
    )

    header_names = {
        header["name"].upper()
        for header in params["headerParameters"]["parameters"]
    }
    assert "X-INGEST-API-KEY" in header_names
    assert "X-ADMIN-API-KEY" in header_names
    assert "x-admin-api-key" not in {
        header["name"] for header in params["headerParameters"]["parameters"]
    }

    retry = params.get("options", {}).get("retry", {})
    assert retry.get("enabled") is True
    assert retry.get("maxTries") >= 3


def test_daily_digest_has_lusaka_timezone() -> None:
    data = _load_workflow("daily_digest_dual_channel.json")
    assert data.get("settings", {}).get("timezone") == "Africa/Lusaka"


def test_bwana_chat_has_no_hardcoded_operator_phone() -> None:
    raw = (N8N_DIR / "bwana_chat_pipeline.json").read_text(encoding="utf-8")
    assert "+260761359005" not in raw
    assert "ADMIN_ALERT_PHONE" in raw


@pytest.mark.parametrize("filename", sorted(DEPRECATED_WORKFLOWS))
def test_deprecated_workflows_marked_inactive(filename: str) -> None:
    data = _load_workflow(filename)
    meta = data.get("meta", {})
    assert meta.get("recommendedActive") is False
    assert data.get("active") is False


def test_error_handler_has_error_trigger() -> None:
    data = _load_workflow("error_handler.json")
    types = {node["type"] for node in data["nodes"]}
    assert "n8n-nodes-base.errorTrigger" in types
    assert data.get("meta", {}).get("n8nWorkflowId") == "zedcvCentralErrorHandler001"


@pytest.mark.parametrize("filename", sorted(CRON_HTTP_RETRY_FILES))
def test_cron_http_nodes_have_retry(filename: str) -> None:
    data = _load_workflow(filename)
    http_nodes = [
        node for node in data["nodes"] if node["type"] == "n8n-nodes-base.httpRequest"
    ]
    assert http_nodes, f"{filename} has no HTTP Request nodes"
    for node in http_nodes:
        retry = node.get("parameters", {}).get("options", {}).get("retry", {})
        assert retry.get("enabled") is True, f"{filename}:{node['name']} missing retry"
        assert retry.get("maxTries", 0) >= 2


def test_resend_health_probe_uses_backend_not_hardcoded_key() -> None:
    data = _load_workflow("resend_health_probe_hourly.json")
    raw = (N8N_DIR / "resend_health_probe_hourly.json").read_text(encoding="utf-8")
    assert "/api/v1/admin/resend/health-probe" in raw
    assert "re_" not in raw
    http_nodes = [
        node for node in data["nodes"] if node["type"] == "n8n-nodes-base.httpRequest"
    ]
    assert http_nodes
    retry = http_nodes[0]["parameters"].get("options", {}).get("retry", {})
    assert retry.get("enabled") is False


def test_subscription_renewal_canonical_not_deprecated() -> None:
    data = _load_workflow("subscription_renewal_reminder.json")
    assert data.get("active") is not False
    assert data.get("meta", {}).get("recommendedActive") is not False
