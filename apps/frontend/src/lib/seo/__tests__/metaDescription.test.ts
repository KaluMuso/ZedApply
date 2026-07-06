import { describe, expect, it } from "vitest";
import {
  buildMetaDescription,
  stripDescriptionMarkup,
} from "@/lib/seo/metaDescription";

describe("stripDescriptionMarkup", () => {
  it("strips markdown headings seen in scraped descriptions", () => {
    const raw =
      "## Overview\nWe are hiring.\n### DUTIES AND RESPONSIBILITIES\n- Do things";
    expect(stripDescriptionMarkup(raw)).toBe(
      "Overview We are hiring. DUTIES AND RESPONSIBILITIES Do things",
    );
  });

  it("strips bold/italic/code emphasis markers", () => {
    expect(stripDescriptionMarkup("**Salary** is *negotiable* for `senior` _staff_")).toBe(
      "Salary is negotiable for senior staff",
    );
  });

  it("strips html tags and collapses whitespace", () => {
    expect(stripDescriptionMarkup("<p>Apply   now</p>\n\n<b>today</b>")).toBe(
      "Apply now today",
    );
  });

  it("returns empty string for null/undefined/empty", () => {
    expect(stripDescriptionMarkup(null)).toBe("");
    expect(stripDescriptionMarkup(undefined)).toBe("");
    expect(stripDescriptionMarkup("   ")).toBe("");
  });
});

describe("buildMetaDescription", () => {
  it("returns short text unchanged (no ellipsis)", () => {
    expect(buildMetaDescription("Accountant needed in Lusaka.")).toBe(
      "Accountant needed in Lusaka.",
    );
  });

  it("truncates to ~160 chars on a word boundary with an ellipsis", () => {
    const raw = `## Overview\n${"lorem ipsum dolor sit amet ".repeat(20)}`;
    const out = buildMetaDescription(raw);
    expect(out.length).toBeLessThanOrEqual(161);
    expect(out.endsWith("…")).toBe(true);
    // Word-boundary cut: the char before the ellipsis is not mid-word space
    // and the output contains no split token from the source vocabulary.
    const body = out.slice(0, -1);
    const words = body.split(" ");
    for (const word of words) {
      expect(["lorem", "ipsum", "dolor", "sit", "amet", "Overview"]).toContain(word);
    }
  });

  it("does not leave trailing punctuation before the ellipsis", () => {
    const raw = `${"word ".repeat(31)}x, ${"tail ".repeat(20)}`;
    const out = buildMetaDescription(raw, 160);
    expect(out).not.toMatch(/[,;:.\s]…$/);
  });

  it("respects a custom max and falls back to empty for empty input", () => {
    expect(buildMetaDescription("", 80)).toBe("");
    const out = buildMetaDescription("alpha beta gamma delta epsilon", 12);
    expect(out).toBe("alpha beta…");
  });
});
