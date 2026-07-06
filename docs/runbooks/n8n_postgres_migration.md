# Runbook: migrate n8n from SQLite to Supabase Postgres

n8n ships on SQLite inside the `n8n_data` volume. That is fine until the
volume is lost (host rebuild) or executions bloat the file. Moving n8n's
own database into our existing Supabase project (its own `n8n` schema)
gives us backups for free and stays inside the $30/mo budget — no new
service.

The compose file (`infra/waha/docker-compose.yml`) already carries the
Postgres env block **commented out** plus live execution-pruning vars.
This runbook is the uncomment procedure.

## Before you switch: export workflows + credentials

Workflows and credentials do **not** migrate automatically — the Postgres
database starts empty. Export them from the running (SQLite) instance
first:

```bash
cd infra/waha
docker compose exec n8n n8n export:workflow --all --output=/tmp/wf.json
docker compose exec n8n n8n export:credentials --all --decrypted --output=/tmp/creds.json
docker compose cp n8n:/tmp/wf.json ./n8n_backup_wf.json
docker compose cp n8n:/tmp/creds.json ./n8n_backup_creds.json
```

Keep `n8n_backup_creds.json` OFF git — it contains decrypted secrets.
(Alternative: skip `--decrypted` and copy the `N8N_ENCRYPTION_KEY` from
the old instance's `/home/node/.n8n/config` into the new one, or re-enter
credentials by hand in the UI — there are only a handful.)

The SQLite file stays untouched in the `n8n_data` volume either way, so
it doubles as the rollback copy.

## 1. Create the schema in Supabase

Supabase dashboard → SQL editor (or `psql`):

```sql
CREATE SCHEMA IF NOT EXISTS n8n;
```

Using a dedicated schema keeps n8n's ~30 tables out of `public`, away
from PostgREST and our app migrations.

## 2. Get the connection details

Supabase dashboard → **Settings → Database**:

- Host: use the **session pooler** host (`aws-0-<region>.pooler.supabase.com`)
  if your server has no IPv6 route (the direct `db.<ref>.supabase.co`
  host is IPv6-only on the free tier). Session mode, port 5432 — n8n
  holds long-lived connections, so do NOT use the transaction pooler
  (port 6543).
- User: `postgres.<project-ref>` (pooler format) or `postgres` (direct).
- Password: the database password (reset it there if unknown).

## 3. Set the env vars

In `infra/waha/.env` (compose-level substitution — NOT
`apps/backend/.env`):

```bash
N8N_PG_HOST=aws-0-eu-central-1.pooler.supabase.com   # example
N8N_PG_DB=postgres
N8N_PG_USER=postgres.abcdefghijklm
N8N_PG_PASSWORD=<database password>
```

## 4. Uncomment the compose block and recreate

In `infra/waha/docker-compose.yml`, uncomment the `DB_TYPE` /
`DB_POSTGRESDB_*` lines under the n8n service, then:

```bash
cd infra/waha
docker compose up -d --force-recreate n8n
docker compose logs -f n8n   # watch for "Migrations finished"
```

n8n creates all of its tables in the `n8n` schema on first boot.

## 5. Re-import workflows + credentials

```bash
docker compose cp ./n8n_backup_creds.json n8n:/tmp/creds.json
docker compose cp ./n8n_backup_wf.json n8n:/tmp/wf.json
docker compose exec n8n n8n import:credentials --input=/tmp/creds.json
docker compose exec n8n n8n import:workflow --input=/tmp/wf.json
docker compose exec n8n rm /tmp/creds.json /tmp/wf.json
```

Then in the UI: re-activate the cron workflows (imports arrive
deactivated), re-assign the error workflow (Settings → Error Workflow →
"Zed CV - Central Error Handler"), and run the Supabase heartbeat
workflow once manually to confirm credentials survived.

Note on the repo's n8n-sync CI: the importer is update-only (it matches
by workflow name), so it only converges workflows that already exist.
The CLI import above creates them; after that, CI sync keeps working as
before. (If you skip the CLI route you'd have to create empty workflows
with matching names first — the CLI path is simpler.)

## 6. Verify

- `docker compose exec n8n n8n list:workflow` shows the expected set.
- Supabase SQL editor: `SELECT count(*) FROM n8n.workflow_entity;`
- The mandatory 6-hourly Supabase heartbeat runs green.
- Kill/recreate the container once more; workflows must persist.

## Rollback

1. Re-comment the `DB_TYPE` / `DB_POSTGRESDB_*` lines in
   `docker-compose.yml`.
2. `docker compose up -d --force-recreate n8n` — n8n falls back to the
   untouched SQLite file in the `n8n_data` volume (state as of the
   switchover).
3. Optionally `DROP SCHEMA n8n CASCADE;` in Supabase once you're sure.

## Pruning (already live)

`EXECUTIONS_DATA_PRUNE=true`, `EXECUTIONS_DATA_MAX_AGE=168` (7 days) and
`EXECUTIONS_DATA_PRUNE_MAX_COUNT=10000` are set unconditionally in the
compose file — they apply to SQLite today and to Postgres after the
switch, keeping execution history from eating the Supabase free tier.
