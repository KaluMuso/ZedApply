# Outreach Toolkit — Institutional Partnership Acquisition

## Elevator pitch (30 seconds)

> ZedApply is Zambia's AI job-matching platform. We help your graduating students move from training to employment — with CV parsing, skills-based matching, apprenticeship placement tracking, and WhatsApp job digests. Upload your cohort once; we handle onboarding, matching, and outcome reporting for NAP and donor reporting.

## Benefits for institutions

1. **Zero individual marketing** — bulk CSV import + invite links
2. **Placement accountability** — real-time dashboard: CV → match → apply → placed
3. **NAP alignment** — apprenticeship and industrial attachment feeds
4. **Donor-ready metrics** — placement rates, time-to-placement, sector breakdown
5. **Free tier for students** — institutional partnership unlocks cohort tools at no student cost (pilot)

## Benefits for students

1. AI CV parsing (no manual data entry)
2. Matches on WhatsApp daily
3. Application tracking Kanban
4. Internship / apprenticeship discovery

## Demo flow (15 minutes)

### 1. Admin setup (2 min)
```bash
# Create institution
POST /api/v1/admin/institutions
{
  "name": "TEVETA Pilot College",
  "institution_type": "tvet",
  "province": "Lusaka",
  "partner_program": "nap"
}

# Create cohort
POST /api/v1/admin/institutions/{id}/cohorts
{
  "name": "2026 Electrical Trades",
  "label": "NAP-Pilot",
  "expected_headcount": 120,
  "graduation_date": "2026-12-15"
}
```

### 2. Bulk import (3 min)
Upload CSV (`Phone, Email, Full Name`) → generates invite links:
`https://zedapply.com/auth?invite={token}`

### 3. Student onboarding (5 min)
- Student opens invite link on phone
- OTP verify → auto-linked to institution
- Upload CV → instant matches
- Show WhatsApp digest preview

### 4. Counselor dashboard (3 min)
- `/institution/dashboard` — cohort funnel
- Placement rate, apprenticeship count

### 5. Graduate pipeline (2 min)
```bash
POST /api/v1/admin/institutions/{id}/cohorts/{id}/batch-match
```
→ matches generated for all students with CVs

## Email template (career services)

**Subject:** Free job matching for your 2026 graduates

Dear [Career Services Officer],

We would like to offer [Institution Name] free access to ZedApply's cohort onboarding tools for your [Program] graduating class.

**What we provide:**
- Bulk student onboarding via CSV (no per-student setup)
- AI CV parsing and job matching
- Placement tracking dashboard for your office
- Alignment with Zambia's National Apprenticeship Programme

**What we need:**
- A CSV of student phone numbers (+260 format)
- 30 minutes for a demo with your team

Reply to schedule a pilot for [Cohort size] students.

Best regards,  
ZedApply Partnerships Team

## WhatsApp invite template (for n8n)

```
Hi {name}! {institution} has enrolled you on ZedApply — Zambia's AI job matcher.

Tap to activate your profile and see apprenticeship & job matches:
{invite_url}

Questions? Reply HELP
```

## Objection handling

| Objection | Response |
|-----------|----------|
| "We already use email job boards" | ZedApply matches by skills + sends WhatsApp digests; we track who applied and got placed |
| "Students won't sign up" | Bulk invite + OTP on phone they already use for WhatsApp |
| "Data privacy?" | Consent at signup; counselors see aggregates; employers need student consent |
| "Cost?" | Free tier for students; institutional dashboard included in pilot |

## Materials checklist

- [ ] One-pager PDF (export from this doc)
- [ ] 3-min Loom: student onboarding flow
- [ ] Sample CSV template
- [ ] Pilot MOU template (legal review)
- [ ] NAP alignment slide (30/70 model + placement tracking)
