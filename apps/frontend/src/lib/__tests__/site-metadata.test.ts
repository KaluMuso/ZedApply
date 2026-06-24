import { describe, expect, it } from "vitest";
import {
  buildCanonicalUrl,
  jobOgImageUrl,
  pageMetadata,
  SITE_DEFAULT_TITLE,
  SITE_URL,
  siteDefaultMetadata,
} from "../site-metadata";

describe("siteDefaultMetadata", () => {
  it("sets the branded default title and OpenGraph tags", () => {
    expect(siteDefaultMetadata.title).toMatchObject({
      default: SITE_DEFAULT_TITLE,
      template: "%s - Zed Apply",
    });
    expect(siteDefaultMetadata.openGraph).toMatchObject({
      title: SITE_DEFAULT_TITLE,
      siteName: "Zed Apply",
      type: "website",
    });
    expect((siteDefaultMetadata.openGraph?.images as any)?.[0]).toMatchObject({
      url: "/api/og",
      width: 1200,
      height: 630,
    });
  });

  it("does not set a global canonical (child routes define their own)", () => {
    expect(siteDefaultMetadata.alternates?.canonical).toBeUndefined();
  });
});

describe("buildCanonicalUrl", () => {
  it("builds absolute URLs from paths", () => {
    expect(buildCanonicalUrl("/jobs")).toBe(`${SITE_URL}/jobs`);
    expect(buildCanonicalUrl("jobs")).toBe(`${SITE_URL}/jobs`);
  });

  it("strips trailing slashes except root", () => {
    expect(buildCanonicalUrl("/jobs/")).toBe(`${SITE_URL}/jobs`);
    expect(buildCanonicalUrl("/")).toBe(`${SITE_URL}/`);
  });
});

describe("pageMetadata", () => {
  it("returns a short tab title and matching social cards", () => {
    const meta = pageMetadata({
      title: "Jobs",
      description: "Browse open roles across Zambia.",
    });
    expect(meta.title).toBe("Jobs");
    expect(meta.openGraph?.title).toBe("Jobs - Zed Apply");
    expect(meta.twitter?.title).toBe("Jobs - Zed Apply");
    expect(meta.alternates?.canonical).toBeUndefined();
  });

  it("sets canonical and openGraph url when path is provided", () => {
    const meta = pageMetadata({
      title: "Jobs",
      description: "Browse open roles across Zambia.",
      path: "/jobs",
    });
    expect(meta.alternates?.canonical).toBe(`${SITE_URL}/jobs`);
    expect(meta.openGraph?.url).toBe(`${SITE_URL}/jobs`);
  });
});

describe("jobOgImageUrl", () => {
  it("builds an absolute OG image URL with encoded job id", () => {
    expect(jobOgImageUrl("job/123?x=1")).toBe(
      `${SITE_URL}/api/og?jobId=job%2F123%3Fx%3D1`,
    );
  });
});
