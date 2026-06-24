# ZedApply Government Skills Pipeline

Deliverables for the Training → Graduation → Apprenticeship → Employment initiative.

| # | Deliverable | Document |
|---|-------------|----------|
| 1 | Skills Pipeline Audit | [SKILLS_PIPELINE_AUDIT.md](./SKILLS_PIPELINE_AUDIT.md) |
| 2 | Institutional Opportunity Map | [INSTITUTIONAL_OPPORTUNITY_MAP.md](./INSTITUTIONAL_OPPORTUNITY_MAP.md) |
| 3 | Apprenticeship Matching Design | [APPRENTICESHIP_MATCHING_DESIGN.md](./APPRENTICESHIP_MATCHING_DESIGN.md) |
| 4 | Institution Dashboard Design | [INSTITUTION_DASHBOARD_DESIGN.md](./INSTITUTION_DASHBOARD_DESIGN.md) |
| 5 | Cohort Import System | Implemented: `POST /admin/institutions/{id}/cohorts/{id}/import-csv` |
| 6 | Placement Analytics Design | [PLACEMENT_ANALYTICS_DESIGN.md](./PLACEMENT_ANALYTICS_DESIGN.md) |
| 7 | Outreach Toolkit | [OUTREACH_TOOLKIT.md](./OUTREACH_TOOLKIT.md) |
| 8 | Partnership Roadmap | [PARTNERSHIP_ROADMAP.md](./PARTNERSHIP_ROADMAP.md) |
| 9 | Technical Implementation Plan | [TECHNICAL_IMPLEMENTATION_PLAN.md](./TECHNICAL_IMPLEMENTATION_PLAN.md) |
| 10 | Deployment PRs | This branch |

## Target institutions seed data

[TARGET_INSTITUTIONS.csv](./TARGET_INSTITUTIONS.csv)

## Quick start (admin)

```bash
# 1. Create institution
POST /api/v1/admin/institutions

# 2. Create cohort
POST /api/v1/admin/institutions/{id}/cohorts

# 3. Import students CSV (Phone, Email, Full Name)
POST /api/v1/admin/institutions/{id}/cohorts/{cohort_id}/import-csv

# 4. Assign counselor
POST /api/v1/admin/institutions/{id}/staff

# 5. On graduation — batch match
POST /api/v1/admin/institutions/{id}/cohorts/{cohort_id}/batch-match
```

Student invite URL: `https://zedapply.com/auth?invite={token}`

Counselor dashboard: `/institution/dashboard`
