import { describe, expect, it } from "vitest";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { buildBreadcrumbJsonLd, buildFaqJsonLd } from "@/lib/seo/jsonld";
import { getSeoCombo, SEO_COMBOS, SEO_LOCATIONS } from "@/lib/seo/registry";
import { estimateKeywordCoverage, getAllHubSitemapEntries } from "@/lib/seo/sitemap-urls";
import { getLocationHub, LOCATION_HUBS } from "@/lib/seo-hubs";

describe("seo registry", () => {
  it("expands location hubs beyond the original nine cities", () => {
    expect(SEO_LOCATIONS.length).toBeGreaterThanOrEqual(16);
    expect(LOCATION_HUBS.length).toBe(SEO_LOCATIONS.length);
  });

  it("resolves legacy location hub lookups", () => {
    expect(getLocationHub("lusaka")?.title).toBe("Jobs in Lusaka");
    expect(getLocationHub("kasama")?.filterValue).toBe("Kasama");
  });

  it("builds location × industry combo hubs", () => {
    const combo = getSeoCombo("ngo-jobs-lusaka");
    expect(combo?.title).toContain("NGO");
    expect(combo?.filters).toEqual(
      expect.arrayContaining([
        { key: "q", value: "NGO" },
        { key: "location", value: "Lusaka" },
      ]),
    );
    expect(SEO_COMBOS.length).toBeGreaterThanOrEqual(90);
  });

  it("maps hub filters to JobsPageClient initial state", () => {
    expect(
      hubFiltersToJobsState([
        { key: "location", value: "Ndola" },
        { key: "employment_type", value: "internship" },
        { key: "list_preset", value: "closing" },
        { key: "sort", value: "recent" },
      ]),
    ).toEqual({
      initialLocation: "Ndola",
      initialEmploymentType: "internship",
      initialListPreset: "closing",
      initialSort: "recent",
    });
  });
});

describe("seo sitemap urls", () => {
  it("emits segmented hub sitemap entries with canonical URLs", () => {
    const entries = getAllHubSitemapEntries();
    expect(entries.length).toBeGreaterThan(100);
    expect(entries.some((entry) => entry.path === "/explore/mining-jobs-solwezi")).toBe(
      true,
    );
    expect(entries.every((entry) => entry.url.startsWith("https://"))).toBe(true);
  });

  it("reports keyword coverage metrics", () => {
    const coverage = estimateKeywordCoverage();
    expect(coverage.hubPages).toBeGreaterThan(100);
    expect(coverage.totalKeywordTargets).toBeGreaterThan(coverage.primaryKeywords);
  });
});

describe("seo jsonld", () => {
  it("builds breadcrumb and FAQ structured data", () => {
    const breadcrumb = buildBreadcrumbJsonLd([
      { name: "Home", path: "/" },
      { name: "Jobs in Lusaka", path: "/jobs/location/lusaka" },
    ]);
    expect(breadcrumb["@type"]).toBe("BreadcrumbList");
    expect(breadcrumb.itemListElement).toHaveLength(2);

    const faq = buildFaqJsonLd([
      { question: "Is ZedApply free?", answer: "Yes, with a free tier." },
    ]);
    expect(faq["@type"]).toBe("FAQPage");
    expect(faq.mainEntity).toHaveLength(1);
  });
});
