import { describe, expect, it } from "vitest";
import {
  buildBreadcrumbJsonLd,
  buildCollectionPageJsonLd,
  buildFaqJsonLd,
} from "@/lib/seo-jsonld";
import { getAllHubSitemapEntries } from "@/lib/seo/sitemap-urls";
import { hubPath } from "@/lib/seo/hub-filters";
import {
  getSeoCombo,
} from "@/lib/seo/registry";
import { isJobIdSlug } from "@/lib/job-slug";

describe("seo programmatic hubs", () => {
  it("generates 100+ indexable hub page URLs", () => {
    expect(getAllHubSitemapEntries().length).toBeGreaterThanOrEqual(100);
  });

  it("builds location × industry combos with valid paths", () => {
    const combo = getSeoCombo("ngo-jobs-lusaka");
    expect(combo).toBeDefined();
    expect(hubPath(combo!)).toBe("/explore/ngo-jobs-lusaka");
    expect(combo?.title).toContain("NGO");
    expect(combo?.title).toContain("Lusaka");
  });
});

describe("job-slug", () => {
  it("detects UUID job permalinks", () => {
    expect(isJobIdSlug("550e8400-e29b-41d4-a716-446655440000")).toBe(true);
    expect(isJobIdSlug("lusaka")).toBe(false);
    expect(isJobIdSlug("ngo")).toBe(false);
  });
});

describe("seo-jsonld", () => {
  it("builds CollectionPage, BreadcrumbList, and FAQPage schemas", () => {
    const collection = buildCollectionPageJsonLd({
      name: "NGO Jobs in Lusaka",
      description: "Test",
      path: "/jobs/lusaka/ngo",
    });
    expect(collection["@type"]).toBe("CollectionPage");

    const crumbs = buildBreadcrumbJsonLd([
      { name: "Home", path: "/" },
      { name: "Jobs", path: "/jobs" },
    ]);
    expect(crumbs.itemListElement).toHaveLength(2);

    const faq = buildFaqJsonLd([{ question: "Q?", answer: "A." }]);
    expect(faq.mainEntity).toHaveLength(1);
  });
});
