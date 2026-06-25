# Google Search Console Monitoring

Operational guide for ZedApply SEO indexation monitoring (admin dashboard + weekly cron).

## Setup (one-time)

### 1. Create a Google Cloud service account

1. [Google Cloud Console](https://console.cloud.google.com/) → IAM → Service Accounts → Create
2. Grant no GCP roles required (GSC uses Search Console property access only)
3. Create JSON key → download

### 2. Add service account to Search Console

1. [Google Search Console](https://search.google.com/search-console) → **Settings** → **Users and permissions**
2. Add the service account email (e.g. `zedapply-gsc@project.iam.gserviceaccount.com`) as **Full** or **Restricted** with read access

### 3. Backend environment (OCI)

On the OCI server (`apps/backend/.env`):

```bash
# Full JSON key on one line (escape quotes) OR base64-encoded
GSC_SERVICE_ACCOUNT_JSON='{"type":"service_account",...}'
GSC_SITE_URL=https://www.zedapply.com/
```

Recreate backend after change:

```bash
docker compose up -d --force-recreate zedcv-backend
```

### 4. Apply migration

```bash
# migration 149_seo_gsc_snapshots.sql
supabase db push   # or your usual migration path
```

## Admin dashboard

**URL:** `/admin/seo` (admin JWT required)

Shows:

- GSC API connection status
- Live indexation audit (hub sitemap count, 28-day impressions, orphans)
- Historical weekly snapshots

**Capture snapshot** stores a row in `seo_gsc_snapshots` for trend tracking.

## API endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/api/v1/admin/seo/gsc-health` | Admin JWT | GSC connectivity + sitemap stats |
| GET | `/api/v1/admin/seo/indexation-audit` | Admin JWT | Orphan detection + crawl probe |
| GET | `/api/v1/admin/seo/snapshots` | Admin JWT | Recent snapshots |
| POST | `/api/v1/admin/seo/snapshots` | Admin JWT | Manual snapshot |
| POST | `/api/v1/admin/seo/gsc-snapshot` | Cron API key | Weekly n8n automation |

## Weekly n8n cron

Schedule: **Mondays 06:00 Africa/Lusaka**

```http
POST https://api.zedapply.com/api/v1/admin/seo/gsc-snapshot
X-INGEST-API-KEY: <INGEST_API_KEY>
```

Response includes `impressions`, `clicks`, `orphan_count` for alerting.

### Optional alert

If `orphan_count > 50` or `status != ok`, send WhatsApp via existing admin alert workflow.

## Orphan definitions

| Reason | Meaning | Action |
| --- | --- | --- |
| `zero_impressions_28d` | Hub in sitemap, 0 GSC impressions (28d) | Add internal links; request indexing in GSC |
| `http_4xx` / `http_5xx` | Live URL not returning 200 | Fix route/deploy bug |

**Note:** `unlinked_hub_count` counts hubs not in the footer — expected for combo pages. Only `orphans` list needs action.

## Works without GSC credentials

The indexation audit still:

- Fetches `/sitemap/hubs.xml` from production
- HTTP-probes sample hub URLs
- Reports sitemap reachability errors

GSC impressions/orphan detection requires credentials.

## Manual smoke test

```bash
# Admin JWT
curl -s -H "Authorization: Bearer $ADMIN_JWT" \
  https://api.zedapply.com/api/v1/admin/seo/gsc-health | jq .

curl -s -H "Authorization: Bearer $ADMIN_JWT" \
  https://api.zedapply.com/api/v1/admin/seo/indexation-audit | jq '.sitemap_hub_count, .orphans | length'

# Cron
curl -s -X POST -H "X-INGEST-API-KEY: $INGEST_API_KEY" \
  https://api.zedapply.com/api/v1/admin/seo/gsc-snapshot | jq .
```

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `not_configured` | Set `GSC_SERVICE_ACCOUNT_JSON` + recreate backend |
| `site not in verified sites` | Add service account in GSC; match `GSC_SITE_URL` exactly (trailing slash) |
| `google-auth is required` | Rebuild backend image after `requirements.txt` change |
| Empty hub count | SEO hubs not deployed yet, or `sitemap/hubs.xml` unreachable from API server |
