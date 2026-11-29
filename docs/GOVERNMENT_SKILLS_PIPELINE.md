# Government Skills & Apprenticeship Pipeline

**Status:** Phase 1 foundation shipped (migration 150 + API + institution dashboard).

ZedApply as the digital bridge: **Training Institutions → Apprenticeships → Employment** in Zambia.

---

## Architecture overview

```mermaid
flowchart LR
  subgraph Phase1
    TI[training_institutions]
    IA[institution_admins]
  end
  subgraph Phase2
    IC[institution_cohorts]
    CI[cohort_imports]
    CM[cohort_members]
  end
  subgraph Phase3
    J[jobs placement types]
    M[match_jobs_for_user + filter]
  end
  subgraph Phase4
    D[Institution Dashboard]
    A[placement_outcomes analytics]
  end
  subgraph Phase5
    O[cohort_onboarding]
    W[WhatsApp welcome]
  end
  subgraph Phase6
    ECR[employer_cohort_requests]
    ETS[employer_talent_shortlists]
  end
  TI --> IC
  IC --> CI --> CM
  CM --> O --> M
  O --> W
  CM --> A --> D
  ECR --> TI
  ETS --> CM
  J --> M
```

---

## Deliverables map

| Deliverable | Implementation |
|-------------|----------------|
| Institutional Mapping Database | `training_institutions` + seed data (TEVETA, NAP, YRC) |
| Cohort Import System | `POST /institutions/me/cohorts/{id}/import` (CSV, 5 MB) |
| Apprenticeship Matching Engine | `/apprenticeships` + `placement_matching.py` |
| Institution Dashboard | `GET /institutions/me/dashboard` + `/institutions/dashboard` UI |
| Employer Integration Layer | `/employers/cohorts/*` requests + shortlists + talent pools |
| Placement Analytics System | `placement_outcomes` + dashboard aggregates |
| Growth Loop Model | See § Growth loop below |

---

## CSV cohort upload format

Required columns: `full_name`, `phone` (+260XXXXXXXXX).

Optional: `email`, `program`, `trade`, `year_of_study`, `skills` (comma-separated in quotes), `student_number`.

Example:

```csv
full_name,phone,email,program,trade,year_of_study,skills
John Banda,<ADMIN_PHONE>,john@example.com,Level 3 Certificate,Electrical Installation,2,"wiring,PLC,safety"
Mary Zulu,0970000023,mary@example.com,Trade Test,Welding,1,arc welding
```

Batch sizes tested for: 50, 100, 500, 1000+ (chunked upsert every 100 rows).

---

## Onboarding automation flow

When an institution admin calls `POST /institutions/me/cohorts/{id}/onboard`:

1. **Provision user** — create/link `users` row (`is_student=true`, institution link)
2. **Synthetic CV** — `cohort-provisioned://` CV with parsed_data from CSV fields
3. **Embed** — `gemini-embedding-001` via existing cache layer
4. **Match** — `run_on_demand_match_for_user` (batch limit 20)
5. **WhatsApp** — welcome message with match count + link to `/matches`

---

## API reference (new routes)

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| GET | `/institutions` | Public | List TEVETA/colleges/trade schools |
| GET | `/institutions/{id}` | Public | Institution detail |
| GET | `/institutions/me/dashboard` | Institution admin | Placement analytics |
| GET | `/institutions/me/cohorts` | Institution admin | List cohorts |
| POST | `/institutions/me/cohorts` | Institution admin | Create cohort |
| POST | `/institutions/me/cohorts/{id}/import` | Institution admin | Bulk CSV upload |
| POST | `/institutions/me/cohorts/{id}/onboard` | Institution admin | Run automation |
| GET | `/apprenticeships` | Public | Apprenticeship/internship feed |
| POST | `/employers/cohorts/requests` | Employer | Request student cohort |
| POST | `/employers/cohorts/shortlist` | Employer | Shortlist student |
| POST | `/admin/institutions` | Admin | Create institution |
| POST | `/admin/institutions/{id}/admins/{user_id}` | Admin | Assign institution admin |

Full contract: `docs/openapi.yaml`.

---

## Growth loop

```
Institution onboarded
  → CSV cohort upload (50–1000+ students)
    → Automated profiles + matching
      → WhatsApp onboarding
        → Applications / placements recorded
          → Success stories + placement rate on dashboard
            → More institutions join (TEVETA / NAP referrals)
```

---

## Success criteria checklist

- [x] Ability to onboard 1,000+ users in a single CSV batch (chunked upsert)
- [x] Measurable placement tracking per institution (dashboard stats + `placement_outcomes`)
- [x] Automated WhatsApp onboarding for cohorts (`cohort_onboarding.py`)

---

## Ops: enabling an institution

1. Apply migration `150_government_skills_pipeline.sql` on Supabase.
2. `POST /admin/institutions` — create or verify seeded institution.
3. `POST /admin/institutions/{id}/admins/{user_id}` — grant coordinator/admin role.
4. Institution admin signs in → `/institutions/dashboard`.
5. Create cohort → upload CSV → **Run onboarding**.

---

## Future phases (not in this PR)

- Student bonus in `match_jobs_for_user` RPC (requires new migration — invariant)
- Institution SSO / TEVETA API integration
- NAP apprenticeship job scraper via n8n
- Public institution directory page on marketing site
- Placement outcome recording UI for coordinators
