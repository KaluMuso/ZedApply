import { describe, expect, it } from "vitest";
import {
  getCategoryLanding,
  getLocationLanding,
  SEO_CATEGORY_LANDINGS,
  SEO_LOCATION_LANDINGS,
} from "@/lib/seo-landing-pages";

describe("seo-landing-pages", () => {
  it("resolves known location slugs case-insensitively", () => {
    expect(getLocationLanding("Lusaka")?.label).toBe("Lusaka");
    expect(getLocationLanding("lusaka")?.query).toBe("Lusaka");
    expect(getLocationLanding("unknown")).toBeNull();
  });

  it("resolves hyphenated category slugs", () => {
    expect(getCategoryLanding("human-resources")?.skill).toBe("human resources");
    expect(getCategoryLanding("data-analysis")?.label).toBe("Data Analysis");
    expect(getCategoryLanding("missing")).toBeNull();
  });

  it("keeps landing lists unique by slug", () => {
    const locationSlugs = SEO_LOCATION_LANDINGS.map((entry) => entry.slug);
    const categorySlugs = SEO_CATEGORY_LANDINGS.map((entry) => entry.slug);
    expect(new Set(locationSlugs).size).toBe(locationSlugs.length);
    expect(new Set(categorySlugs).size).toBe(categorySlugs.length);
  });
});
