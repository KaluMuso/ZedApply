# Apply growth n8n workflow changes (prod)

**Instance:** `https://automation.vergeo.company`

Use this runbook after merging [PR #379](https://github.com/KaluMuso/ZedApply/pull/379).

---

## Option A — n8n MCP (Cursor)

Re-authenticate in **Cursor → Settings → MCP → n8n-mcp → Connect** (Cloud Agents use a separate session from Desktop).

Then run these MCP tool calls in order:

### 1. Deactivate duplicate workflows

```
unpublish_workflow workflowId=MW5KETbBdrAOk04y
unpublish_workflow workflowId=XAmpEqMqahFa6uOI
unpublish_workflow workflowId=9szi5Hx0EGCrDo8P
unpublish_workflow workflowId=Gun5al1RkCKPSlfW
```

### 2. Update canonical daily digest (timezone fix)

```
update_workflow workflowId=j6U2CDRZi0FI5G32
  (apply nodes/settings from infra/n8n/daily_digest_dual_channel.json — Africa/Lusaka timezone)
publish_workflow workflowId=j6U2CDRZi0FI5G32
```

### 3. Import + activate new workflows

Create from repo JSON (or use `create_workflow_from_code` / import via UI):

| File | Schedule |
|------|----------|
| `weekly_digest_dual_channel.json` | Mon 08:00 CAT |
| `growth_insights_content_daily.json` | Daily 09:00 CAT |
| `user_retention_daily.json` | Daily 10:00 CAT |
| `referral_weekly_digest.json` | Mon 11:00 CAT |

Activate each after import:

```
publish_workflow workflowId=<new-id>
```

### 4. Verify

```
search_workflows query=digest limit=20
```

Expected active: `j6U2CDRZi0FI5G32`, `bqBV6XNPu3z3Ikx5`, + 4 new growth workflows.  
Expected inactive: `MW5KETbBdrAOk04y`, `XAmpEqMqahFa6uOI`.

---

## Option B — REST API script (no MCP)

1. Generate API key: n8n → **Settings → n8n API**
2. Export secrets:

```bash
export N8N_HOST="https://automation.vergeo.company"
export N8N_API_KEY="your-key"
```

3. Preview:

```bash
python scripts/n8n_growth_apply.py --dry-run
```

4. Apply:

```bash
python scripts/n8n_growth_apply.py --apply
```

5. List state:

```bash
python scripts/n8n_growth_apply.py --list
```

---

## Option C — Manual UI (5 min)

See [RUNBOOK_N8N_DIGEST_DEDUP.md](./RUNBOOK_N8N_DIGEST_DEDUP.md) for deactivation steps, then import the 4 new JSON files from `infra/n8n/` via **Workflows → Import**.

---

## Smoke test after apply

```bash
# Growth insights (needs INGEST_API_KEY on OCI)
curl -s -H "X-INGEST-API-KEY: $INGEST_API_KEY" \
  https://api.zedapply.com/api/v1/admin/growth/insights | jq '.content_hooks[:3]'

# Health
curl -s https://api.zedapply.com/api/v1/health | jq '.waha'
```

In n8n → Executions, confirm no new runs from deactivated workflow IDs.
