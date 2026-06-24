# Indexation Plan — ZedApply SEO

## Goals

- Maximize impressions for Zambia employment intent queries
- Keep crawl budget focused on pages with live listings
- Monitor coverage weekly in Google Search Console

## Sitemap strategy

| Sitemap | Purpose | Update cadence |
| --- | --- | --- |
| `sitemap.xml` | Static pages, brand trust URLs | Weekly |
| `sitemap/hubs.xml` | 169 programmatic hubs | Daily revalidate (ISR 1h) |
| `sitemap/jobs.xml` | Job permalinks | Hourly revalidate |
| `sitemap/companies.xml` | Employer profiles | Hourly revalidate |
| `sitemap/tenders.xml` | Procurement listings | Hourly revalidate |
| `sitemap/internships.xml` | Internship subset | Hourly revalidate |

Submit all six URLs in GSC → Sitemaps. Confirm `robots.txt` lists each child sitemap.

## Phase 1 (week 1–2): Launch validation

- [ ] Deploy PR to production (Vercel)
- [ ] Request indexing for `/sitemap/hubs.xml` in GSC
- [ ] Spot-check 10 hub URLs: 200 status, canonical, JSON-LD valid (Rich Results Test)
- [ ] Fix `/internships` — confirm no 404 from old sitemap entry
- [ ] Validate `CollectionPage`, `FAQPage`, `BreadcrumbList` on sample hub

## Phase 2 (week 3–4): Crawl reinforcement

- [ ] Monitor GSC Coverage → "Discovered, not indexed" for hub URLs
- [ ] Internal link audit: every hub reachable within 3 clicks from `/` (footer + cross-links)
- [ ] Orphan detection: compare `getAllHubSitemapEntries()` vs GSC indexed URLs monthly

## Phase 3 (month 2–3): Performance & quality

- [ ] Core Web Vitals on hub templates (LCP < 2.5s mobile)
- [ ] Depublish combo hubs with 0 results for 30+ days (return noindex or 404)
- [ ] Add `lastmod` from jobs API max `posted_at` per hub (future enhancement)

## Indexation monitoring checklist

| Signal | Tool | Action if bad |
| --- | --- | --- |
| Indexed hub count | GSC Pages | Increase internal links to lagging URLs |
| Crawl stats spike | GSC Settings → Crawl stats | Verify no infinite pagination |
| Soft 404 on empty hubs | GSC Coverage | Add minimum-results gate + noindex |
| Duplicate titles | GSC Enhancements | Differentiate H1/meta per combo |

## Orphan page detection (manual script)

```bash
# Extract hub paths from codebase
rg -o '/jobs/location/[a-z0-9-]+' apps/frontend/src/lib/seo/

# Compare against sitemap
curl -s https://www.zedapply.com/sitemap/hubs.xml | rg -o '<loc>[^<]+</loc>'
```

## noindex policy

| Condition | Action |
| --- | --- |
| Job not found | `noindex` (existing) |
| Hub with 0 jobs for 30 days | `noindex` until listings return (future) |
| Auth/dashboard routes | `robots.txt` disallow (existing) |
| Account deleted | `noindex` (existing) |

## Deployment checklist

1. Merge PR → Vercel production deploy
2. Smoke: `curl -I https://www.zedapply.com/explore/ngo-jobs-lusaka`
3. Smoke: `curl -s https://www.zedapply.com/sitemap/hubs.xml | head`
4. GSC: resubmit sitemaps
5. Plausible: watch `/jobs/location/*` landing referrers from organic
