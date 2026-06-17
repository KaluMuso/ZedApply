#!/usr/bin/env python3
"""
Sync local n8n workflow JSON files to a running n8n instance.

Usage:
  export N8N_HOST="https://automation.vergeo.company"
  export N8N_API_KEY="your-api-key"
  python scripts/n8n_sync.py

It looks for `meta.n8nWorkflowId` in each JSON file. If present, it PUTs the workflow
to /api/v1/workflows/{id}. If not, it skips or creates it.
"""

import os
import glob
import json
import urllib.request
import urllib.error
import sys

N8N_HOST = os.environ.get("N8N_HOST", "http://localhost:5678").rstrip("/")
N8N_API_KEY = os.environ.get("N8N_API_KEY")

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
    sync_workflows()
