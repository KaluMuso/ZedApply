# SEO Coverage Report — ZedApply Programmatic Expansion

**Date:** 2026-06-24  
**Scope:** Phase 1 discovery audit + post-implementation inventory

## Executive summary

ZedApply had a solid SEO foundation (metadata utilities, job/company JSON-LD, segmented entity sitemaps, 16 hub pages). This expansion increases **programmatic hub coverage ~10×** (16 → 169+ hub URLs) while preserving crawl segmentation and adding conversion blocks on every hub.

## Current SEO assets

### Static indexable pages (13)

| Route | Metadata | Structured data |
| --- | --- | --- |
| `/` | `page.tsx` absolute title | Organization + WebSite + SearchAction |
| `/jobs` | `pageMetadata` | — |
| `/companies` | `pageMetadata` | — |
| `/tenders` | `pageMetadata` | — |
| `/internships` | `pageMetadata` | CollectionPage + FAQ + Breadcrumb |
| `/pricing`, `/about`, `/contact`, `/security` | `pageMetadata` | — |
| `/legal/*` (4 pages) | `legalPageMetadata` | Article OG |

### Dynamic entity pages (live DB)

| Pattern | Scale (sitemap cap) | JSON-LD |
| --- | --- | --- |
| `/jobs/[id]` | 50,000 | JobPosting |
| `/companies/[slug]` | 50,000 | Organization |
| `/tenders/[id]` | 50,000 | — |
| `/m/[token]` | Unbounded (not in sitemap) | — |

### Programmatic hub pages (169+)

| Route pattern | Count | Data source |
| --- | --- | --- |
| `/jobs/location/[slug]` | 16 | Jobs API `location` filter |
| `/jobs/industry/[slug]` | 15 | Jobs API `q` search |
| `/jobs/category/[slug]` | 15 (legacy URLs) | Same as industry |
| `/jobs/experience/[slug]` | 7 | employment_type / work_arrangement / q |
| `/opportunities/[slug]` | 16 | opportunity + intelligence presets |
| `/explore/[slug]` | 100 | location × industry combos |
| `/internships` | 1 | `employment_type=internship` |

### Sitemaps

| URL | Contents | Revalidate |
| --- | --- | --- |
| `/sitemap.xml` | Static/marketing pages | 1h |
| `/sitemap/hubs.xml` | All programmatic hubs | 1h |
| `/sitemap/jobs.xml` | Active job permalinks | 1h |
| `/sitemap/companies.xml` | Company profiles | 1h |
| `/sitemap/tenders.xml` | Tender pages | 1h |
| `/sitemap/internships.xml` | Internship job IDs | 1h |

### Metadata & canonicals

- Central utilities: `apps/frontend/src/lib/site-metadata.ts`
- All new hub routes set `path` for canonical + OG URL
- Root layout intentionally omits global canonical (prevents child bleed)

### Robots

- Dynamic `robots.ts` blocks authenticated surfaces (`/auth`, `/profile`, `/matches`, etc.)
- `host` + 6 child sitemaps declared

### Internal linking (post-expansion)

- Footer **Browse jobs** column (6 high-intent links)
- Every hub page: related locations, industries, intelligence collections, combos
- Breadcrumb nav on all hub pages

## Indexable page inventory

| Category | Estimated count |
| --- | --- |
| Static/marketing | 13 |
| Programmatic hubs | 169 |
| Job detail pages | 1,000–50,000 (live DB) |
| Company pages | 100–50,000 (live DB) |
| Tender pages | 100–50,000 (live DB) |
| **Total indexable ceiling** | **~150,000+** |

## Keyword coverage (primary targets)

| Dimension | Hub pages | Example keywords |
| --- | --- | --- |
| Locations | 16 | jobs in Lusaka, Kitwe, Solwezi, Kalumbila |
| Industries | 15 | NGO jobs Zambia, mining jobs Zambia |
| Opportunity types | 9 | scholarships Zambia, apprenticeships Zambia |
| Experience levels | 7 | entry level jobs Zambia, remote jobs Zambia |
| Location × industry combos | 100 | NGO jobs in Lusaka, mining jobs in Solwezi |
| Intelligence | 7 | new jobs today, closing this week, highest paying |
| **Primary keyword targets** | **154** | Plus long-tail permutations from entity pages |

## Gaps addressed in this PR

1. `/internships` sitemap URL returned 404 — fixed with dedicated page
2. Hub pages lacked canonical tags — fixed via `pageMetadata({ path })`
3. Hubs were sitemap-only (no internal links) — footer + cross-links added
4. No FAQ/Breadcrumb JSON-LD on hubs — added via `SeoHubShell`
5. Limited location/industry coverage — expanded 16 → 169 hub URLs
6. No conversion capture on SEO pages — `SeoLeadCapture` CTA block added

## Remaining opportunities

- Tender detail `JobPosting`-style structured data
- `hreflang` if Chinyanja/Chewa localisation ships
- GSC API indexation monitoring — see `docs/seo/GSC_MONITORING.md`
- Scholarships/grants as first-class DB entities (currently keyword search over jobs)
