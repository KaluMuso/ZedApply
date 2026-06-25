# Landing Page Inventory — ZedApply SEO

**Total programmatic hub URLs:** 172 (in `/sitemap/hubs.xml`)

## By route template

| Template | Count | Example |
| --- | --- | --- |
| `/jobs/location/{slug}` | 16 | `/jobs/location/lusaka` |
| `/jobs/industry/{slug}` | 15 | `/jobs/industry/mining` |
| `/jobs/category/{slug}` | 18 | `/jobs/category/ngo-jobs-zambia` |
| `/jobs/experience/{slug}` | 7 | `/jobs/experience/entry-level` |
| `/opportunities/{slug}` | 16 | `/opportunities/scholarships` |
| `/explore/{slug}` | 100 | `/explore/banking-jobs-ndola` |
| `/internships` | 1 | `/internships` |

## Static marketing pages

`/`, `/jobs`, `/companies`, `/tenders`, `/pricing`, `/about`, `/contact`, `/security`, `/legal/*` (4)

## Dynamic entity pages (API-driven sitemaps)

| Template | Sitemap | Max entries |
| --- | --- | --- |
| `/jobs/{id}` | `sitemap/jobs.xml` | 50,000 |
| `/companies/{slug}` | `sitemap/companies.xml` | 50,000 |
| `/tenders/{id}` | `sitemap/tenders.xml` | 50,000 |
| Internship job IDs | `sitemap/internships.xml` | 50,000 |

## Rendering strategy

| Page type | Strategy | Revalidate |
| --- | --- | --- |
| Hub pages | SSG (`generateStaticParams`) | 1h (`revalidate`) |
| Intelligence hubs | SSG + live job list (client fetch) | 30min |
| Job listings on hubs | Client-side pagination via Jobs API | Real-time |
| Entity detail | SSR / ISR | Per-route |

## Source of truth

Hub definitions: `apps/frontend/src/lib/seo/`

Sitemap URL generator: `apps/frontend/src/lib/seo/sitemap-urls.ts`
