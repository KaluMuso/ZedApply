# Skills Pipeline Audit

**Date:** 2026-06-24  
**Scope:** ZedApply readiness for institutional cohort onboarding (50–1,000 students)

## Executive summary

ZedApply had strong **individual** job-seeker infrastructure (OTP auth, CV parsing, hybrid matching, WhatsApp digests, application Kanban) but **no first-class institution or cohort model**. This audit drove migration `149` and the institution portal APIs shipped in this PR.

## Cohort scale readiness

| Capability | 50 | 100 | 500 | 1,000 | Status (post-PR) |
|------------|----|----|-----|-------|-------------------|
| Bulk invite (CSV) | — | — | — | — | **New** `POST /admin/institutions/{id}/cohorts/{id}/import-csv` |
| Invite deep links | — | — | — | — | **New** `?invite=token` on `/auth` |
| Institution staff dashboard | — | — | — | — | **New** `/institution/dashboard` |
| Cohort placement analytics | — | — | — | — | **New** `GET /institutions/cohorts/{id}/analytics` |
| Cohort-scoped batch match | — | — | — | — | **New** `POST .../batch-match` |
| Apprenticeship job type | — | — | — | — | **New** `employment_type=apprenticeship` |
| Placement match boost | — | — | — | — | **New** app-layer (+8 pts apprenticeships for cohort students) |

## What existed before

### Registration & onboarding
- OTP-first auth (`/auth/otp/request`, `/auth/otp/verify`)
- 3-step profile onboarding: CV → skills → preferences
- Student verification API (`/me/student-verification`) — backend only, no UI
- `is_student` flag on `users` (migration 126)

### Bulk operations (data, not users)
- Company CSV import (`/admin/companies/import-csv`)
- Tender CSV import
- Nightly batch match for **all** users (`/admin/batch-match`)
- CV upload queue drain (`/admin/cv-queue/drain`)

### Matching
- RPC `match_jobs_for_user` — 50% semantic / 20% skills / 15% experience / 10% location / 5% recency
- `employment_type=internship` feed at `/internships`
- No `apprenticeship` type

### Placement tracking (per user)
- Application Kanban via `saved_jobs.application_status`
- `analytics_events` funnel (cv_uploaded → first_match_shown → apply_click)

### Gaps identified
1. No `institutions`, `cohorts`, or `institution_members` tables
2. No bulk student provisioning
3. No counselor/admin role for training orgs (only platform `admin` / B2B `employer`)
4. No org-level placement reporting
5. No WhatsApp cohort invite templates (deferred — abuse surface)
6. No sponsored institutional billing tier

## Gaps remaining (Phase 2+)

| Gap | Risk | Recommended next step |
|-----|------|----------------------|
| Bulk CV ZIP upload per cohort | Medium | Queue via `cv_upload_queue` + phone mapping CSV |
| WhatsApp auto-onboarding for cohorts | High (abuse) | n8n template after invite, not auto-register |
| Student matching RPC weight change | Invariant | Keep app-layer boost; seek approval before RPC change |
| Youth Resource Centre self-registration | Low | `institution_type=youth_resource_centre` + public apply form |
| Employer cohort reservation | Medium | Extend employer portal with cohort shortlist requests |
| Institutional billing / sponsored tiers | Money flow | Manual `welcome_match_bonus` for pilots |

## Verification flows

- **Phone:** E.164 `+260XXXXXXXXX` (unchanged invariant)
- **Institution link:** Invite token redeemed at OTP verify
- **Student ID:** Existing `student_verifications` admin queue (wire UI next)

## Profile generation

- Unchanged: CV upload → Gemini parse → embed → on-demand match
- Cohort graduation trigger: `POST .../batch-match` after CSV import + CV collection period
