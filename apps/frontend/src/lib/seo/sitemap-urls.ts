import { buildCanonicalUrl } from "@/lib/site-metadata";
import {
  SEO_COMBOS,
  SEO_EXPERIENCE_LEVELS,
  SEO_INDUSTRIES,
  SEO_INTELLIGENCE_PAGES,
  SEO_LOCATIONS,
  SEO_OPPORTUNITY_TYPES,
  hubPath,
  type SeoHub,
} from "./registry";

export interface SitemapHubEntry {
  url: string;
  path: string;
  priority: number;
  changeFrequency: "daily" | "weekly" | "monthly";
}

function hubSitemapEntry(
  hub: SeoHub,
  priority: number,
  changeFrequency: SitemapHubEntry["changeFrequency"] = "daily",
): SitemapHubEntry {
  const path = hubPath(hub);
  return {
    path,
    url: buildCanonicalUrl(path),
    priority,
    changeFrequency,
  };
}

/** All programmatic hub URLs for sitemap generation. */
export function getAllHubSitemapEntries(): SitemapHubEntry[] {
  return [
    ...SEO_LOCATIONS.map((hub) => hubSitemapEntry(hub, 0.75)),
    ...SEO_INDUSTRIES.map((hub) => hubSitemapEntry(hub, 0.74)),
    ...SEO_OPPORTUNITY_TYPES.map((hub) => hubSitemapEntry(hub, 0.73)),
    ...SEO_EXPERIENCE_LEVELS.map((hub) => hubSitemapEntry(hub, 0.72)),
    ...SEO_COMBOS.map((hub) => hubSitemapEntry(hub, 0.7)),
    ...SEO_INTELLIGENCE_PAGES.map((hub) =>
      hubSitemapEntry(hub, 0.78, "daily"),
    ),
    // The "legacy category URLs" block that used to live here emitted
    // /jobs/category/{industry}-jobs-zambia for every industry — but that
    // route's data source uses bare slugs, so all 15 URLs returned 404
    // straight from the sitemap. Removed 2026-07-04.
  ];
}

/** Estimate keyword coverage from hub definitions. */
export function estimateKeywordCoverage(): {
  hubPages: number;
  primaryKeywords: number;
  comboKeywords: number;
  totalKeywordTargets: number;
} {
  const hubPages = getAllHubSitemapEntries().length;
  const primaryKeywords =
    SEO_LOCATIONS.length +
    SEO_INDUSTRIES.length +
    SEO_OPPORTUNITY_TYPES.length +
    SEO_EXPERIENCE_LEVELS.length +
    SEO_INTELLIGENCE_PAGES.length;
  const comboKeywords = SEO_COMBOS.length;
  return {
    hubPages,
    primaryKeywords,
    comboKeywords,
    totalKeywordTargets: primaryKeywords + comboKeywords,
  };
}
