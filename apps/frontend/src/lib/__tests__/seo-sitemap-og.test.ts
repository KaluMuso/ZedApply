import { describe, expect, it } from "vitest";
import { buildSitemapXml, formatSitemapLastmod } from "@/lib/sitemap-xml";
import { normalizeOgMatchCard } from "@/lib/og-image-builder";

describe("sitemap-xml", () => {
  it("builds valid urlset XML with escaped characters", () => {
    const xml = buildSitemapXml([
      {
        url: "https://www.zedapply.com/jobs/abc?ref=1&x=2",
        lastmod: "2026-06-01T12:00:00.000Z",
        changefreq: "weekly",
        priority: 0.6,
      },
    ]);
    expect(xml).toContain('<?xml version="1.0" encoding="UTF-8"?>');
    expect(xml).toContain("<loc>https://www.zedapply.com/jobs/abc?ref=1&amp;x=2</loc>");
    expect(xml).toContain("<lastmod>2026-06-01T12:00:00.000Z</lastmod>");
  });

  it("formatSitemapLastmod returns ISO strings", () => {
    expect(formatSitemapLastmod("2026-06-01T12:00:00Z")).toBe(
      "2026-06-01T12:00:00.000Z",
    );
    expect(formatSitemapLastmod(undefined)).toBeUndefined();
  });
});

describe("normalizeOgMatchCard", () => {
  it("maps match-card API fields into OG card input", () => {
    expect(
      normalizeOgMatchCard({
        title: " Software Engineer ",
        company: "Zed Bank",
        location: "Lusaka",
        score: 87,
        top_matched_skills: ["Python", "SQL", "FastAPI", "Docker"],
      }),
    ).toEqual({
      title: "Software Engineer",
      company: "Zed Bank",
      location: "Lusaka",
      score: 87,
      topSkills: ["Python", "SQL", "FastAPI"],
    });
  });
});
