# Institution Dashboard Design

## Users

| Role | Access |
|------|--------|
| `counselor` | Read cohort analytics, member list |
| `admin` | Same + future: invite staff, export reports |
| Platform `admin` | Create institutions, import CSV, assign staff |

## Routes

### Frontend (`/institution`)

| Path | Purpose |
|------|---------|
| `/institution/dashboard` | All cohorts + summary stats |
| `/institution/cohorts/[id]` | Single cohort placement funnel |

### API

| Method | Path | Auth |
|--------|------|------|
| GET | `/institutions/me` | Institution staff JWT |
| GET | `/institutions/cohorts/{id}/analytics` | Institution staff |
| GET | `/institutions/cohorts/{id}/members` | Institution staff |
| POST | `/admin/institutions` | Platform admin |
| POST | `/admin/institutions/{id}/cohorts` | Platform admin |
| POST | `/admin/institutions/{id}/cohorts/{id}/import-csv` | Platform admin |
| POST | `/admin/institutions/{id}/cohorts/{id}/batch-match` | Platform admin |
| POST | `/admin/institutions/{id}/staff` | Platform admin |

## Dashboard widgets

### Cohort overview card
- Total / active / invited / graduated students
- CV upload %
- First match %
- Applied %
- Placed %
- Apprenticeship / internship placement counts

### Funnel (per cohort)
```
Invited → Registered → CV uploaded → First match → Applied → Placed
```

Data sources:
- `institution_members.status`
- `analytics_events`
- `saved_jobs.application_status`
- `placement_outcomes`

## Wireframes (ASCII)

```
┌─────────────────────────────────────────────────────────┐
│ TEVETA · counselor · Lusaka                             │
├─────────────────────────────────────────────────────────┤
│ Cohorts                                                 │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ 2026 Electrical Trades (NAP-Pilot)        Details → │ │
│ │ Students: 120 · CV: 78% · Applied: 34% · Placed: 18%│ │
│ └─────────────────────────────────────────────────────┘ │
│ ┌─────────────────────────────────────────────────────┐ │
│ │ 2026 Hospitality (Tourism sector)         Details → │ │
│ │ Students: 85 · CV: 65% · Applied: 28% · Placed: 12% │ │
│ └─────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

## Phase 2 enhancements

- CSV export of cohort outcomes
- Employer demand heatmap (skills × sector)
- WhatsApp broadcast to non-registered invitees (via n8n)
- Compare cohorts year-over-year
