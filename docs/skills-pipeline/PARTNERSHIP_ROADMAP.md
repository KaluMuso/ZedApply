# Partnership Roadmap

## Growth loop

```mermaid
flowchart LR
  A[Institution partnership] --> B[Cohort CSV import]
  B --> C[Student invite links]
  C --> D[OTP signup + CV upload]
  D --> E[Matches + applications]
  E --> F[Placements tracked]
  F --> G[Success stories]
  G --> A
```

## Phases

### Phase 1 — Foundation (shipped in this PR)
- [x] Institution + cohort schema
- [x] CSV bulk invite import
- [x] Invite token auth flow
- [x] Institution counselor dashboard
- [x] Apprenticeship employment type + feeds
- [x] Placement match boost for cohort students
- [x] Cohort batch matching

### Phase 2 — Pilot (weeks 1–4)
- [ ] Onboard TEVETA + 1 trades college (50–120 students)
- [ ] Student verification UI (wire existing API)
- [ ] n8n WhatsApp invite workflow
- [ ] Monthly outcome CSV for NAP reporting

### Phase 3 — Scale (months 2–3)
- [ ] 5 institutions, 500+ students
- [ ] Youth Resource Centre self-registration
- [ ] Bulk CV ZIP import
- [ ] Employer apprenticeship posting UI
- [ ] `/admin/funnel?institution_id=` filter

### Phase 4 — National (months 4–12)
- [ ] Constituency skills program integration
- [ ] Institutional billing / sponsored tiers
- [ ] RPC student matching mode (with invariant approval)
- [ ] Public placement statistics page

## KPIs

| KPI | Phase 2 | Phase 3 | Phase 4 |
|-----|---------|---------|---------|
| Partner institutions | 2 | 8 | 30 |
| Cohort students onboarded | 150 | 1,000 | 5,000 |
| Invite redemption rate | 55% | 65% | 70% |
| 90-day placement rate | 15% | 25% | 30% |
| Apprenticeship placements | 20 | 150 | 800 |

## Government alignment

| Initiative | ZedApply contribution |
|------------|----------------------|
| NAP pilot (1,000 apprentices) | Cohort tracking + apprenticeship feed |
| TEVETA bursary holders | Bulk onboarding at graduation |
| Apprenticeship Bill 2026 | Placement outcome records |
| 8NDP priority sectors | Sector-tagged cohorts + job matching |

## Risk register

| Risk | Mitigation |
|------|------------|
| Low student redemption | WhatsApp invite via n8n; counselor follow-up list |
| Institution IT friction | CSV-only import; no SSO required for pilot |
| Sparse apprenticeship jobs | Encourage employer portal posts; scrape NAP host enterprises |
| Budget ($30/mo) | Gemini cache; batch match off-peak; free tiers |
