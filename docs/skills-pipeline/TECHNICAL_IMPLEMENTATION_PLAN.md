# Technical Implementation Plan

## Shipped in this PR

### Database (migrations 149–150)

| Object | Purpose |
|--------|---------|
| `institutions` | Training org registry |
| `cohorts` | Graduating classes / intakes |
| `institution_members` | Students + counselors |
| `institution_invites` | Bulk invite tokens |
| `placement_outcomes` | Placement fact table |
| `cohort_member_stats` view | Member count aggregates |

### Backend

| Module | Responsibility |
|--------|----------------|
| `app/schemas/institutions.py` | Pydantic models |
| `app/api/v1/admin_institutions.py` | Admin CRUD + CSV import + batch match |
| `app/api/v1/institutions.py` | Counselor portal API |
| `app/api/v1/placements.py` | Public apprenticeship/internship feeds |
| `app/services/institution_invites.py` | Token generation + redemption |
| `app/services/institution_csv.py` | CSV parsing |
| `app/services/institution_analytics.py` | Cohort metrics |
| `app/services/placement_matching.py` | Student placement boost |
| `app/core/institution_auth.py` | Staff membership guard |

### Frontend

| Path | Purpose |
|------|---------|
| `/institution/dashboard` | Counselor overview |
| `/institution/cohorts/[id]` | Cohort analytics detail |
| `AuthPageClient` | `?invite=` token storage |

### Auth change

`OTPVerify.invite_token` → `redeem_institution_invite()` on verify

### Employment types added

- `apprenticeship`
- `industrial_attachment`

## Deployment steps

### 1. Apply migrations
```bash
# On Supabase (prod / staging branch)
# Apply 149_institutions_skills_pipeline.sql
# Apply 150_apprenticeship_placement_indexes.sql
```

### 2. Deploy backend (OCI)
```bash
docker compose build zedcv-backend
docker compose up -d --force-recreate zedcv-backend
```

### 3. Deploy frontend (Vercel)
Push branch → preview smoke:
- `/institution/dashboard` (requires staff user)
- `/auth?invite=test` (token flow)

### 4. Smoke tests
```bash
# Create institution (admin JWT)
curl -X POST https://api.zedapply.com/api/v1/admin/institutions \
  -H "Authorization: Bearer $ADMIN_JWT" \
  -H "Content-Type: application/json" \
  -d '{"name":"Pilot TVET","institution_type":"tvet","province":"Lusaka"}'

# Import cohort CSV
curl -X POST .../cohorts/{id}/import-csv \
  -H "Authorization: Bearer $ADMIN_JWT" \
  -F "file=@students.csv"

# Public apprenticeship feed
curl https://api.zedapply.com/api/v1/placements/apprenticeships
```

## OpenAPI

Update `docs/openapi.yaml` with:
- `/admin/institutions/*`
- `/institutions/*`
- `/placements/*`
- `invite_token` on `OTPVerify`

## Tests

```bash
cd apps/backend && GEMINI_API_KEY=fake-key OPENROUTER_API_KEY=fake-key \
  python3 -m pytest tests/test_institutions.py tests/test_placement_matching.py -v
```

## Rollback

1. Revert backend deploy
2. Migrations are additive — no rollback required unless dropping tables
3. Frontend revert removes `/institution` routes

## Next PRs (recommended)

1. **Student verification UI** — wire `/me/student-verification`
2. **n8n cohort invite workflow** — WhatsApp template after CSV import
3. **Admin institution UI** — tab in `/admin` for CSV upload
4. **Employer apprenticeship posts** — extend employer job form
5. **Bulk CV import** — ZIP + phone mapping → `cv_upload_queue`
