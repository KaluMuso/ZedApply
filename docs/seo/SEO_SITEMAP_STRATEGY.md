# Sitemap Strategy — ZedApply SEO

## Architecture

Segmented sitemaps prevent a single 50k+ XML file and let GSC report indexation per content type.

```
robots.txt
├── sitemap.xml          → static/marketing (13 URLs)
├── sitemap/hubs.xml     → programmatic SEO hubs (172 URLs)
├── sitemap/jobs.xml     → /jobs/{id} permalinks
├── sitemap/companies.xml
├── sitemap/tenders.xml
└── sitemap/internships.xml
```

## Incremental updates

| Sitemap | Trigger | Implementation |
| --- | --- | --- |
| `hubs.xml` | Hub config change (deploy) | `getAllHubSitemapEntries()` |
| `jobs.xml` | New job posted | `revalidate: 3600` + API `lastmod` |
| `companies.xml` | Company profile update | Same pattern |
| `tenders.xml` | Tender ingest | Same pattern |

## Priority guidance

| URL type | Priority | changefreq |
| --- | --- | --- |
| Homepage | 1.0 | weekly |
| `/jobs`, `/tenders` | 0.9 | daily |
| Location hubs | 0.75 | daily |
| Industry hubs | 0.74 | daily |
| Combo hubs | 0.70 | daily |
| Intelligence | 0.78 | daily |
| Job permalinks | 0.6 | weekly |

## Crawl budget notes

- Do not add authenticated routes to any sitemap
- `/m/[token]` viral shares excluded (unbounded, low SEO value)
- Combo expansion gated to 100 curated pairs — expand only when ≥5 live jobs per combo

## Monitoring

Weekly: GSC → Sitemaps → compare "Discovered" vs "Indexed" per child sitemap.
