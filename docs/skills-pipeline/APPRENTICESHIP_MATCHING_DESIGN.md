# Apprenticeship Matching Design

## Goals

Match graduating students and apprentices to:

- Apprenticeships (`employment_type=apprenticeship`)
- Internships (`internship`)
- Industrial attachments (`industrial_attachment`)
- Graduate placements (full-time / contract for recent grads)

## Architecture (safe — no RPC weight changes)

```
CV embedding (768-dim, gemini-embedding-001)
        ↓
match_jobs_for_user RPC (unchanged weights)
        ↓
App-layer placement boost (placement_matching.py)
        ↓
Preference re-rank (matching.py — existing)
        ↓
store_matches → WhatsApp digest / institution analytics
```

## Placement type bonuses (institution students only)

| `employment_type` | Bonus | Cap |
|-------------------|-------|-----|
| `apprenticeship` | +8 | 8 (PLACEMENT_BONUS_CAP) |
| `internship` | +6 | 8 |
| `industrial_attachment` | +5 | 8 |

**Eligibility:** Active `institution_members` row with `role=student`.

**Rationale:** Aligns with NAP's work-based learning focus without touching the 50/20/15/10/5 RPC invariant.

## Public feeds

| Endpoint | Filter |
|----------|--------|
| `GET /placements/apprenticeships` | `employment_type=apprenticeship` |
| `GET /placements/internships` | `employment_type=internship` |
| `GET /placements/industrial-attachments` | `industrial_attachment` |

## Placement outcome tracking

`placement_outcomes` table records:

- `placement_type`: employment | apprenticeship | internship | industrial_attachment | graduate_placement
- `status`: matched → applied → interviewing → placed → confirmed
- Links to `job_id` when sourced from ZedApply corpus

Institution dashboards aggregate from:

1. `placement_outcomes` (explicit placements)
2. `saved_jobs.application_status` (user Kanban)
3. `analytics_events` (activation funnel)

## Future: RPC-level student mode (requires approval)

Roadmap item from `ROADMAP_2026_Q3.md §4`:

- Optional `p_student_mode=true` on RPC
- Experience waiver for internships
- Hard filter option for placement types only

**Do not implement without explicit invariant approval.**

## Employer recommendations

For institution counselors, surface:

1. Top matched employers from cohort aggregate `matched_skills`
2. Companies in NAP priority sectors with active apprenticeship posts
3. Employer portal contact requests (consent-gated)

## Match score explanation

Placement boost appends to RPC explanation:

> "placement boost (+8 for apprenticeship)"
