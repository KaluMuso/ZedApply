# Institutional Opportunity Map — Zambia Skills Ecosystem

**Last updated:** 2026-06-24

## Government programmes

| Programme | Ministry / body | Scale | Priority sectors | ZedApply angle |
|-----------|-----------------|-------|------------------|----------------|
| **National Apprenticeship Programme (NAP)** | Labour + Technology & Science | 1,000 apprentices (pilot) | Mining, agriculture, energy, tourism | Placement tracking + apprenticeship feed |
| **TEVETA** | Regulator for TVET | 13,686 bursaries (2026) | All trades | Partner for trades college cohort imports |
| **SDEP (EU/ILO)** | Labour — Skills Advisory Committee | Funds NAP pilot | Work-based learning | Outcome reporting for donors |
| **Constituency Skills Programs** | MPs / local government | Variable | Community trades | Youth Resource Centre type in schema |
| **National Critical Skills List** | Labour | Policy | Workforce planning | Match students to priority skills |
| **Apprenticeship Bill (2026)** | Labour | Replaces 1965 Act | 30/70 theory/practice | Apprenticeship job type + placement analytics |

### Key ministries

1. **Ministry of Labour and Social Security** — NAP coordination, Skills Advisory Committee
2. **Ministry of Technology and Science** — TVET bursaries, polytechnic roadmap
3. **Ministry of Youth, Sport and Arts** — Youth employment programmes
4. **Ministry of Education** — University graduate pipeline

## Institution categories (database `institution_type`)

| Type | Examples | Acquisition channel |
|------|----------|---------------------|
| `tvet` | TEVETA-accredited centres | TEVETA partnership |
| `trades_college` | Ndola trades, regional colleges | Direct + MP constituency |
| `vocational_centre` | Private VTCs | Bulk pilot offers |
| `university` | UNZA, CBU, Mulungushi | Career services office |
| `youth_resource_centre` | District YRCs | Self-service registration (Phase 5) |
| `government_agency` | TEVETA, MLSS secretariat | Policy / reporting dashboards |
| `ngo` | Visionary Students Initiative, ILO partners | Demo at Jobs Conference |

## Target institutions (seed list)

See `docs/skills-pipeline/TARGET_INSTITUTIONS.csv` for the initial outreach database.

### Tier 1 — Pilot partners (0–3 months)

| Institution | Type | Province | Programme hook |
|-------------|------|----------|----------------|
| TEVETA | government_agency | National | NAP coordination |
| Copperbelt University | university | Copperbelt | Graduate placement |
| Zambia Institute of Business Studies | tvet | Lusaka | Trades cohort |
| Livingstone Institute of Business & Engineering | trades_college | Southern | Tourism / energy NAP sectors |

### Tier 2 — Scale (3–6 months)

| Institution | Type | Province |
|-------------|------|----------|
| Evelyn Hone College | tvet | Lusaka |
| Natural Resources Development College | tvet | Lusaka |
| Kabwe Institute of Technology | trades_college | Central |
| Kitwe Institute of Technology | trades_college | Copperbelt |
| Mulungushi University | university | Central |

### Tier 3 — National coverage (6–12 months)

- All 10 provincial youth resource centres
- Constituency skills program coordinators (156 constituencies)
- Private sector host enterprises (mining, agriculture) via employer portal extension

## Employer demand signals

- NAP host enterprises in 4 priority sectors
- Existing ZedApply job corpus + `companies` registry
- Employer portal (`employers` table) for apprenticeship postings

## Partnership KPIs (Phase 10)

| KPI | Target (pilot) | Measurement |
|-----|----------------|-------------|
| Institutions onboarded | 3 | `institutions` count |
| Students imported | 500 | `institution_members` |
| Invite redemption rate | >60% | invites redeemed / created |
| CV upload rate (cohort) | >70% | analytics per cohort |
| Placement rate (90 days post-grad) | >25% | `placement_outcomes` + Kanban |
