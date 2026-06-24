# ZedApply Programmatic SEO Expansion Plan

## Executive summary

ZedApply now has a scalable programmatic SEO system targeting **1,000+ indexable hub pages** that pull live job data from `GET /api/v1/jobs`, refresh every **60 seconds** (ISR `revalidate = 60`), and convert visitors via **WhatsApp-first CTAs**.

---

## Phase 1: SEO audit (baseline)

### Existing (pre-expansion)

| Asset | Status |
|-------|--------|
| `/jobs`, `/jobs/[uuid]` | Job listing + detail with JobPosting JSON-LD |
| `/jobs/location/[slug]` | 9 location hubs (now **49 towns**) |
| `/jobs/category/[slug]` | 10 category/high-intent hubs |
| `/companies`, `/tenders` | Employer + procurement directories |
| Sitemaps | `sitemap.xml` + child XML (`jobs`, `companies`, `tenders`, `internships`) |
| Metadata | `pageMetadata()` + `generateMetadata` on dynamic routes |
| Schema | Organization/WebSite, JobPosting, CollectionPage (partial) |

### Gaps fixed in this expansion

- `/internships` listed in sitemap but **404** → now live
- No scholarships surface → placeholder hub pages with conversion CTAs
- No location × industry combos → **980 combo pages** (`/jobs/lusaka/ngo`)
- Hub pages lacked canonicals, breadcrumbs, FAQ schema, internal links
- No `seniority_level` API filter → added for experience-level pages
- Footer/nav omitted SEO hubs → Explore column added

### Google Search Console index coverage

**Action required (human):** Submit updated sitemaps in GSC:

1. `https://www.zedapply.com/sitemap.xml`
2. `https://www.zedapply.com/sitemap/hubs.xml` ← **new**
3. `https://www.zedapply.com/sitemap/jobs.xml`
4. `https://www.zedapply.com/sitemap/companies.xml`

Monitor **Pages → Indexed** for `/jobs/*` combo URLs and **Landing pages** for WhatsApp signup UTM conversions (`utm_source=seo` recommended).

---

## Phase 2: Keyword universe

### Locations (49 hubs, expandable to 116 districts)

All major towns across 10 provinces — see `apps/frontend/src/lib/seo/locations.ts`.

### Industries (20)

NGO, Mining, Government, Education, Banking, ICT, Agriculture, Healthcare, Construction, Hospitality, Retail, Manufacturing, Logistics, Legal, Media, Energy, Telecommunications, Accounting, Engineering, Security.

### Job types

| Type | Route pattern |
|------|---------------|
| Jobs | `/jobs/{location}/{industry}` |
| Graduate | `/jobs/zambia/graduate-jobs-zambia` |
| Internships | `/internships`, `/internships/{category}` |
| Scholarships | `/scholarships`, `/scholarships/{slug}` (curated; DB feed TBD) |
| Tenders | `/tenders` (existing) |

### Experience levels

Entry, Graduate, Mid-level, Senior, Remote, Contract, No-experience — via `/jobs/zambia/{slug}` with `seniority_level` API filter.

---

## Phase 3: Page generator system

### Route architecture

```
/jobs                          → main listing
/jobs/[uuid]                   → job detail (UUID detected in catch-all)
/jobs/[location]/[industry]    → programmatic combo (e.g. /jobs/lusaka/ngo)
/jobs/location/[slug]          → location hub
/jobs/category/[slug]          → legacy category hub
/jobs/zambia/[slug]            → nationwide intent pages
/internships                   → all internships
/internships/[category]        → e.g. /internships/engineering
/scholarships                  → scholarship index
/scholarships/[slug]           → e.g. /scholarships/grade-12
```

**Implementation:** `apps/frontend/src/app/jobs/[...slug]/page.tsx` routes UUID job permalinks vs two-segment location/industry combos without conflicting with `jobs/[id]`.

### Data freshness

- Hub pages: `export const revalidate = 60`
- `JobsPageClient` fetches `GET /jobs` on mount + pagination
- Job detail SSR: `fetch(..., { next: { revalidate: 60 } })`

### Pagination

Inherited from `JobsPageClient` → `page` + `per_page` query params.

---

## Phase 4: Conversion funnel

Every hub page includes `SeoConversionCta`:

1. **Primary:** WhatsApp alerts → `/auth?next=/matches`
2. **Fallback:** Email signup → `/auth?channel=email`
3. **Tertiary:** Sign in / pricing links

Component: `apps/frontend/src/components/seo/SeoConversionCta.tsx`

**Measurement:** Add `utm_source=seo_hub&utm_campaign={hub_slug}` to auth links in a follow-up PR; track `auth_completed` events in Plausible/Sentry.

---

## Phase 5: Schema markup

| Schema | Where |
|--------|-------|
| JobPosting | `/jobs/[uuid]` (existing) |
| CollectionPage | All hub pages via `SeoHubShell` |
| BreadcrumbList | All hub pages via `SeoHubShell` |
| FAQPage | Hub pages (3 FAQs per hub) |
| Organization | `/companies/[slug]` (existing) |

Helpers: `apps/frontend/src/lib/seo-jsonld.ts`

---

## Phase 6: Internal linking engine

`SeoInternalLinks` auto-links:

- Same location → other industries
- Same industry → other locations
- Footer **Explore** column → top hubs
- Breadcrumbs on every hub page

Component: `apps/frontend/src/components/seo/SeoInternalLinks.tsx`

---

## Phase 7: High-intent pages

| Page | Route |
|------|-------|
| Top Jobs Today | `/jobs/category/top-jobs-today` |
| Most Applied Jobs | `/jobs/category/most-applied-jobs` |
| Closing Soon | `/jobs/category/fastest-closing-jobs` |
| Highest Paying | `/jobs/zambia/highest-paying-jobs` |
| No Experience | `/jobs/zambia/no-experience-jobs` |
| Fastest Filling | `/jobs/zambia/fastest-filling-jobs` |

---

## Sitemap scaling

| Sitemap | Entries | Revalidate |
|---------|---------|------------|
| `/sitemap.xml` | Static + location + category hubs | 1h |
| `/sitemap/hubs.xml` | **1,000+** programmatic combos + nationwide + internships + scholarships | 1h |
| `/sitemap/jobs.xml` | Up to 50k job permalinks | 1h |
| `/sitemap/companies.xml` | Employer profiles | 1h |
| `/sitemap/tenders.xml` | Tenders | 1h |
| `/sitemap/internships.xml` | Internship job IDs | 1h |

Generator: `apps/frontend/src/lib/seo/combos.ts` → `buildHubSitemapEntries()`

---

## Indexation strategy

1. **Launch:** Submit `sitemap/hubs.xml` to GSC; request indexing for top 20 combos (Lusaka × top industries).
2. **Week 1–2:** Monitor crawl stats; fix any 404s from sitemap drift.
3. **Week 3+:** Expand to full 116 districts (add rows to `locations.ts` → auto-generates combos + sitemap).
4. **Scholarships:** Replace placeholder pages with live DB feed when `scholarships` table ships.
5. **Avoid:** Indexing `/auth`, `/matches`, `/profile` (blocked in `robots.ts`).

---

## Backend changes

- `GET /jobs?seniority_level=intern,entry` — filters on `jobs.seniority_level`
- OpenAPI updated in `docs/openapi.yaml`

---

## Success criteria checklist

| Criterion | Status |
|-----------|--------|
| 1,000+ indexable hub pages | ✅ ~1,075 in `sitemap/hubs.xml` |
| Auto-update within 60s of DB change | ✅ ISR 60s + client-side fetch |
| WhatsApp signups from SEO traffic | 🔲 Requires UTM tracking + GSC monitoring |

---

## File map

```
apps/frontend/src/lib/seo/
  locations.ts      — 49 towns
  industries.ts     — 20 industries
  combos.ts         — combo generator + sitemap URLs
  nationwide.ts     — Zambia-wide intent pages
  internships.ts    — internship categories
  scholarships.ts   — scholarship categories
  high-intent.ts    — high-intent metadata
  experience-levels.ts
  filters.ts        — API filter mapping

apps/frontend/src/components/seo/
  SeoHubShell.tsx       — layout + schema
  SeoConversionCta.tsx  — WhatsApp/email CTAs
  SeoInternalLinks.tsx  — cross-linking

apps/frontend/src/app/jobs/[...slug]/page.tsx  — job detail + combo router
apps/frontend/src/app/sitemap/hubs.xml/route.ts  — hub sitemap
```

---

## Rollback

1. Revert frontend deploy on Vercel.
2. Remove `sitemap/hubs.xml` from `robots.ts` if crawl budget issues arise.
3. Backend `seniority_level` filter is additive — safe to leave deployed.
