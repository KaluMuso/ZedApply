import { describe, expect, it } from "vitest";
import { getAllHubSitemapEntries } from "../sitemap-urls";
import { SEO_LOCATION_LANDINGS } from "@/lib/seo-landing-pages";

/**
 * Every hub URL the sitemap emits must correspond to a route that actually
 * builds. Before 2026-07-04 the sitemap emitted 15 legacy /jobs/category/
 * URLs and 7 /jobs/location/ cities that 404'd (route data source only
 * covered 9 of the 16 registry cities).
 */
describe("hubs sitemap emits only buildable URLs", () => {
  const entries = getAllHubSitemapEntries();

  it("emits no legacy /jobs/category/ URLs", () => {
    const legacy = entries.filter((e) => e.path.startsWith("/jobs/category/"));
    expect(legacy).toEqual([]);
  });

  it("every emitted /jobs/location/ slug exists in SEO_LOCATION_LANDINGS", () => {
    const built = new Set(SEO_LOCATION_LANDINGS.map((l) => l.slug));
    const emitted = entries
      .filter((e) => e.path.startsWith("/jobs/location/"))
      .map((e) => e.path.replace("/jobs/location/", ""));
    expect(emitted.length).toBeGreaterThan(0);
    const missing = emitted.filter((slug) => !built.has(slug));
    expect(missing).toEqual([]);
  });
});
