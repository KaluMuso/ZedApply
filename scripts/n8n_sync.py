#!/usr/bin/env python3
"""
Sync local n8n workflow JSON files to a running n8n instance.

Usage:
  export N8N_HOST="https://automation.vergeo.company"
  export N8N_API_KEY="your-api-key"
  python scripts/n8n_sync.py

  python scripts/n8n_sync.py --validate   # CI: validate exports without API key

It looks for `meta.n8nWorkflowId` in each JSON file. If present, it PUTs the workflow
to /api/v1/workflows/{id}. If not, it skips or creates it.
"""

import argparse
import os
import glob
import json
import urllib.request
import urllib.error
import sys

N8N_HOST = os.environ.get("N8N_HOST", "http://localhost:5678").rstrip("/")
N8N_API_KEY = os.environ.get("N8N_API_KEY")

DEPRECATED_ACTIVE_FALSE = {
    "notification_digest_every_24h.json",
    "daily_digest_workflow.json",
    # Duplicate of user_retention_daily.json (live "User Retention
    # Campaigns"); activating both double-sends nudges.
    "retention_engine_n8n.json",
}


def validate_workflows(n8n_dir: str) -> list[str]:
    """Return list of validation error messages (empty if all pass)."""
    errors: list[str] = []
    json_files = glob.glob(os.path.join(n8n_dir, "*.json"))

    for file_path in sorted(json_files):
        filename = os.path.basename(file_path)
        try:
            with open(file_path, "r", encoding="utf-8") as handle:
                workflow_data = json.load(handle)
        except json.JSONDecodeError as exc:
            errors.append(f"{filename}: invalid JSON ({exc})")
            continue

        if "nodes" not in workflow_data or not isinstance(workflow_data["nodes"], list):
            errors.append(f"{filename}: missing nodes array")

        if filename == "scrape_targets_cron_hourly.json":
            for node in workflow_data.get("nodes", []):
                if node.get("type") != "n8n-nodes-base.httpRequest":
                    continue
                url = node.get("parameters", {}).get("url", "")
                if "/api/v1/admin/scrape-targets/trigger" not in url:
                    errors.append(f"{filename}: scrape trigger URL not fixed")
                if "/admin/scrape-targets/trigger" in url.replace(
                    "/api/v1/admin/scrape-targets/trigger", ""
                ):
                    errors.append(f"{filename}: legacy scrape URL still present")

        if filename == "daily_digest_dual_channel.json":
            tz = workflow_data.get("settings", {}).get("timezone")
            if tz != "Africa/Lusaka":
                errors.append(f"{filename}: timezone must be Africa/Lusaka (got {tz!r})")

        if filename == "bwana_chat_pipeline.json":
            with open(file_path, "r", encoding="utf-8") as handle:
                raw = handle.read()
            if "+260761359005" in raw:
                errors.append(f"{filename}: hardcoded operator phone found")

        with open(file_path, "r", encoding="utf-8") as handle:
            raw = handle.read()
        if "re_" in raw and "RESEND_API_KEY" not in raw and "resend.com" not in raw:
            import re

            if re.search(r"re_[A-Za-z0-9]{8,}", raw):
                errors.append(
                    f"{filename}: hardcoded Resend API key literal found — use backend RESEND_API_KEY"
                )

        if filename in DEPRECATED_ACTIVE_FALSE:
            if workflow_data.get("active") is not False:
                errors.append(f"{filename}: deprecated workflow must set active: false")
            if workflow_data.get("meta", {}).get("recommendedActive") is not False:
                errors.append(
                    f"{filename}: deprecated workflow must set meta.recommendedActive: false"
                )

    return errors


def sync_workflows():
    if not N8N_API_KEY:
        print("ERROR: N8N_API_KEY environment variable is missing.")
        print("Please generate an API key in n8n (Settings -> n8n API).")
        sys.exit(1)

    n8n_dir = os.path.join(os.path.dirname(__file__), "..", "infra", "n8n")
    json_files = glob.glob(os.path.join(n8n_dir, "*.json"))

    headers = {
        "X-N8n-Api-Key": N8N_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    success = 0
    failed = 0

    for file_path in json_files:
        filename = os.path.basename(file_path)
        with open(file_path, "r", encoding="utf-8") as f:
            try:
                workflow_data = json.load(f)
            except json.JSONDecodeError:
                print(f"[{filename}] Invalid JSON, skipping.")
                continue

        workflow_id = workflow_data.get("meta", {}).get("n8nWorkflowId")
        if not workflow_id:
            workflow_id = workflow_data.get("id")

        if not workflow_id:
            print(f"[{filename}] No workflow ID found (meta.n8nWorkflowId or id). Skipping auto-import.")
            continue

        print(f"[{filename}] Syncing workflow {workflow_id}...")
        
        # The REST API expects the workflow object directly
        url = f"{N8N_HOST}/api/v1/workflows/{workflow_id}"
        req = urllib.request.Request(url, data=json.dumps(workflow_data).encode("utf-8"), headers=headers, method="PUT")
        
        try:
            with urllib.request.urlopen(req) as response:
                if response.status == 200:
                    print(f"  -> Success")
                    success += 1
        except urllib.error.HTTPError as e:
            print(f"  -> Failed (HTTP {e.code}): {e.read().decode('utf-8')}")
            failed += 1
        except Exception as e:
            print(f"  -> Failed: {e}")
            failed += 1

    print(f"\nSync complete: {success} succeeded, {failed} failed.")
    if failed > 0:
        sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync or validate n8n workflow exports")
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate infra/n8n JSON exports without calling the n8n API",
    )
    args = parser.parse_args()

    n8n_dir = os.path.join(os.path.dirname(__file__), "..", "infra", "n8n")

    if args.validate:
        validation_errors = validate_workflows(n8n_dir)
        if validation_errors:
            for err in validation_errors:
                print(f"ERROR: {err}")
            sys.exit(1)
        print("All n8n workflow exports passed validation.")
        sys.exit(0)

    sync_workflows()
