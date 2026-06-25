# Keyword Opportunity Matrix — Zambia

**Date:** 2026-06-24  
**Method:** Programmatic combination of locations × industries × opportunity types × experience levels

## Dimensions

### Locations (16 hubs + district long-tail)

| Slug | Primary keyword | Monthly intent (est.) |
| --- | --- | --- |
| lusaka | jobs in Lusaka | Very high |
| kitwe | jobs in Kitwe | High |
| ndola | jobs in Ndola | High |
| livingstone | jobs in Livingstone | Medium |
| kabwe | jobs in Kabwe | Medium |
| chipata | jobs in Chipata | Medium |
| solwezi | jobs in Solwezi | High (mining) |
| mansa | jobs in Mansa | Low–medium |
| kasama | jobs in Kasama | Low–medium |
| chingola | jobs in Chingola | Medium |
| kalumbila | jobs in Kalumbila | Medium (mining camp) |
| mongu | jobs in Mongu | Low–medium |
| luanshya | jobs in Luanshya | Medium |
| mazabuka | jobs in Mazabuka | Low–medium |
| kapiri-mposhi | jobs in Kapiri Mposhi | Low |
| remote | remote jobs Zambia | High |

### Industries (15)

NGO, mining, banking, accounting, agriculture, education, engineering, healthcare, government, ICT, construction, logistics, retail, tourism, manufacturing.

**Pattern:** `{industry} jobs Zambia` → `/jobs/industry/{slug}`

### Opportunity types (9)

| Slug | Keyword pattern | Route |
| --- | --- | --- |
| jobs | jobs in Zambia | `/opportunities/jobs` |
| graduate-jobs | graduate jobs Zambia | `/opportunities/graduate-jobs` |
| apprenticeships | apprenticeships Zambia | `/opportunities/apprenticeships` |
| scholarships | scholarships Zambia | `/opportunities/scholarships` |
| internships | internships Zambia | `/internships` |
| fellowships | fellowships Zambia | `/opportunities/fellowships` |
| grants | grants Zambia | `/opportunities/grants` |
| tenders | tenders Zambia | `/opportunities/tenders` → `/tenders` |
| volunteer | volunteer opportunities Zambia | `/opportunities/volunteer` |

### Experience levels (7)

entry-level, fresh-graduate, experienced, executive, remote, part-time, contract

**Pattern:** `{level} jobs Zambia` → `/jobs/experience/{slug}`

## Combo universe (curated 100)

High-value `{industry} jobs in {location}` pages at `/explore/{industry}-jobs-{location}`.

**Industries in combos:** NGO, mining, banking, accounting, engineering, government, healthcare, ICT, education, agriculture

**Locations in combos:** Lusaka, Kitwe, Ndola, Livingstone, Solwezi, Kabwe, Chipata, Chingola, Kalumbila, remote

### Sample high-priority combos

| URL | Target keyword |
| --- | --- |
| `/explore/ngo-jobs-lusaka` | NGO jobs in Lusaka |
| `/explore/mining-jobs-solwezi` | mining jobs in Solwezi |
| `/explore/banking-jobs-lusaka` | banking jobs in Lusaka |
| `/explore/engineering-jobs-kitwe` | engineering jobs in Kitwe |
| `/explore/healthcare-jobs-ndola` | healthcare jobs in Ndola |
| `/explore/ict-jobs-remote` | ICT jobs remote Zambia |

## Intelligence keywords (7)

| Slug | Keyword |
| --- | --- |
| new-jobs-today | new jobs today Zambia |
| closing-this-week | jobs closing this week Zambia |
| highest-paying-jobs | highest paying jobs Zambia |
| latest-internships | latest internships Zambia |
| latest-scholarships | latest scholarships Zambia |
| latest-apprenticeships | latest apprenticeships Zambia |
| most-competitive-roles | competitive jobs Zambia |

## Total keyword universe

| Tier | Count | Notes |
| --- | --- | --- |
| Primary hub keywords | 54 | location + industry + opportunity + experience |
| Combo long-tail | 100 | location × industry |
| Intelligence | 7 | freshness/urgency intent |
| Legacy category URLs | 15 | `-jobs-zambia` slugs retained |
| Entity permutations | 50,000+ | job title × company × location from `/jobs/[id]` |
| **Implemented hub targets** | **169** | In `/sitemap/hubs.xml` |
| **Theoretical full matrix** | **~1,680** | 16 loc × 15 ind × 7 exp (not all shipped — avoid thin pages) |

## Expansion roadmap (months 2–12)

1. Add remaining districts (Mufulira, Choma, Sesheke, etc.) when job density supports ≥5 live listings
2. Ship scholarship/grant entities as separate content type
3. Employer brand pages (`/companies/{slug}/jobs-in-{city}`)
4. Seasonal hubs (graduate intake 2027, civil service recruitment cycles)
