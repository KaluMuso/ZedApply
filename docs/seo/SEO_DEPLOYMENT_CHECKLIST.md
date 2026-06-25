# SEO Deployment Checklist

## Pre-deploy

- [ ] `npm test` passes in `apps/frontend`
- [ ] `npm run build` succeeds (validates all `generateStaticParams`)
- [ ] No OpenAPI changes required (frontend-only)

## Deploy (Vercel)

1. Merge PR to `master`
2. Confirm Vercel production deploy green
3. Purge CDN cache if stale hub pages observed

## Post-deploy smoke tests

```bash
BASE=https://www.zedapply.com

# Static + fixed internships
curl -sI "$BASE/internships" | head -1

# Hub pages
curl -sI "$BASE/jobs/location/kasama" | head -1
curl -sI "$BASE/jobs/industry/mining" | head -1
curl -sI "$BASE/explore/ngo-jobs-lusaka" | head -1
curl -sI "$BASE/opportunities/new-jobs-today" | head -1

# Sitemaps
curl -s "$BASE/sitemap/hubs.xml" | head -20
curl -s "$BASE/robots.txt" | rg hubs.xml

# Structured data (manual)
# https://search.google.com/test/rich-results?url=$BASE/jobs/location/lusaka
```

## Google Search Console

- [ ] Submit `https://www.zedapply.com/sitemap/hubs.xml`
- [ ] Request indexing for 5 representative hub URLs
- [ ] Monitor Coverage report for 2 weeks

## Rollback

Revert Vercel deployment to previous production build. Hub URLs will 404 until restored — no DB migration involved.

## Files changed (reference)

- `apps/frontend/src/lib/seo/*` — hub definitions, JSON-LD, sitemap helpers
- `apps/frontend/src/components/seo/*` — shell, CTAs, internal links
- `apps/frontend/src/app/jobs/industry|experience/[slug]`
- `apps/frontend/src/app/explore/[slug]`
- `apps/frontend/src/app/opportunities/[slug]`
- `apps/frontend/src/app/internships/page.tsx`
- `apps/frontend/src/app/sitemap/hubs.xml/route.ts`
- `docs/seo/*` — strategy documents
