import type { MetadataRoute } from "next";
import { buildCanonicalUrl } from "@/lib/site-metadata";

// Primary sitemap lists brand/static pages only. Programmatic hub pages are
// segmented in /sitemap/hubs.xml; entity pages in jobs/companies/tenders XML.

export const revalidate = 3600;

export default function sitemap(): MetadataRoute.Sitemap {
  const now = new Date();

  return [
    {
      url: buildCanonicalUrl("/"),
      lastModified: now,
      changeFrequency: "weekly",
      priority: 1.0,
    },
    {
      url: buildCanonicalUrl("/jobs"),
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.9,
    },
    {
      url: buildCanonicalUrl("/companies"),
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.85,
    },
    {
      url: buildCanonicalUrl("/tenders"),
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.85,
    },
    {
      url: buildCanonicalUrl("/internships"),
      lastModified: now,
      changeFrequency: "daily",
      priority: 0.8,
    },
    {
      url: buildCanonicalUrl("/pricing"),
      lastModified: now,
      changeFrequency: "monthly",
      priority: 0.7,
    },
    {
      url: buildCanonicalUrl("/security"),
      lastModified: now,
      changeFrequency: "monthly",
      priority: 0.5,
    },
    {
      url: buildCanonicalUrl("/about"),
      lastModified: now,
      changeFrequency: "monthly",
      priority: 0.5,
    },
    {
      url: buildCanonicalUrl("/contact"),
      lastModified: now,
      changeFrequency: "monthly",
      priority: 0.5,
    },
    {
      url: buildCanonicalUrl("/legal/privacy"),
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.3,
    },
    {
      url: buildCanonicalUrl("/legal/terms"),
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.3,
    },
    {
      url: buildCanonicalUrl("/legal/cookies"),
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.3,
    },
    {
      url: buildCanonicalUrl("/legal/refund"),
      lastModified: now,
      changeFrequency: "yearly",
      priority: 0.3,
    },
    ...SEO_LOCATION_LANDINGS.map((entry) => ({
      url: `${BASE_URL}/jobs/location/${entry.slug}`,
      lastModified: now,
      changeFrequency: "weekly" as const,
      priority: 0.75,
    })),
    ...SEO_CATEGORY_LANDINGS.map((entry) => ({
      url: `${BASE_URL}/jobs/category/${entry.slug}`,
      lastModified: now,
      changeFrequency: "weekly" as const,
      priority: 0.7,
    })),
  ];
}
