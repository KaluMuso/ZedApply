# Placement Analytics Design

## Metrics

### Institution-level
| Metric | Formula | Source |
|--------|---------|--------|
| Placement rate | placed_students / total_students | Kanban + placement_outcomes |
| Time-to-placement | median(days from graduation_date to placed_at) | placement_outcomes |
| Apprenticeship rate | apprenticeship_placed / total_students | placement_outcomes |
| Activation rate | cv_uploaded / total_students | cvs + analytics_events |
| Apply rate | applied / cv_uploaded | saved_jobs |

### National (admin)
| Metric | Source |
|--------|--------|
| Students in pipeline | `institution_members` count |
| NAP sector distribution | `cohorts.program_type` + placement_type |
| Employer demand | jobs by employment_type + skills |

## Schema

### `placement_outcomes`
Primary fact table for institutional reporting.

```sql
placement_type IN (
  'employment', 'apprenticeship', 'internship',
  'industrial_attachment', 'graduate_placement'
)
status IN ('matched', 'applied', 'interviewing', 'placed', 'confirmed', 'withdrawn')
```

### View: `cohort_member_stats`
Pre-aggregates member counts by cohort status (migration 150).

## Dashboard API response (`CohortAnalytics`)

```json
{
  "cohort_id": "uuid",
  "cohort_name": "2026 Electrical Trades",
  "total_students": 120,
  "cv_uploaded": 94,
  "first_match": 88,
  "applied": 41,
  "placed": 22,
  "placement_rate": 0.1833,
  "apprenticeship_placed": 8,
  "internship_placed": 6
}
```

## Reporting cadence

| Report | Audience | Frequency |
|--------|----------|-----------|
| Cohort snapshot | Institution counselor | Real-time (API) |
| NAP pilot outcomes | MLSS / ILO | Monthly CSV export |
| Platform growth | ZedApply ops | Weekly (extend `/admin/funnel`) |

## Future: `GET /admin/funnel?institution_id=`

Filter activation funnel by institution members — low-risk extension using existing `analytics_events` + join on `institution_members.user_id`.

## Privacy

- Counselors see aggregate counts + member names/phones (staff role)
- Employers never see institution affiliation without student consent
- PII governed by existing RLS on `users` and `institution_members`
