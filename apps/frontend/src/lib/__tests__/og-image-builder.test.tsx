import { describe, it, expect } from "vitest";
import { Children, isValidElement, type ReactElement, type ReactNode } from "react";
import {
  buildJobOgImageElement,
  buildMatchOgImageElement,
  buildSiteOgImageElement,
  normalizeOgJobCard,
  normalizeOgMatchCard,
} from "@/lib/og-image-builder";

/**
 * Satori (next/og) throws
 *   "Expected <div> to have explicit display: flex or display: none if it has
 *    more than one child node"
 * during render and returns an EMPTY 200 image/png — which silently broke every
 * job/match WhatsApp/Facebook OG preview (`{company} · {location}` and
 * `{card.score}%` compiled to multiple text children on a plain div). Encode the
 * rule so the failure can't silently regress.
 */
function satoriMultiChildViolations(node: ReactNode, path = "root"): string[] {
  if (!isValidElement(node)) return [];
  const el = node as ReactElement<{ children?: ReactNode; style?: { display?: string } }>;
  const kids = Children.toArray(el.props.children);
  const display = el.props.style?.display;
  const out: string[] = [];
  if (typeof el.type === "string" && kids.length > 1 && display !== "flex" && display !== "none") {
    out.push(`${path} <${el.type}> has ${kids.length} children without display:flex/none`);
  }
  kids.forEach((child, i) => out.push(...satoriMultiChildViolations(child, `${path}>${i}`)));
  return out;
}

describe("OG image builders satisfy Satori's multi-child rule", () => {
  it("job card with real data renders without a bare multi-child div", () => {
    const el = buildJobOgImageElement(
      normalizeOgJobCard({
        title: "OFFICE MANAGER",
        company: "Vepmac Consultancy Services",
        location: "Solwezi",
      }),
    );
    expect(satoriMultiChildViolations(el)).toEqual([]);
  });

  it("job card default fallback is clean", () => {
    expect(satoriMultiChildViolations(buildJobOgImageElement(normalizeOgJobCard(null)))).toEqual([]);
  });

  it("match card is clean", () => {
    const el = buildMatchOgImageElement(
      normalizeOgMatchCard({
        title: "Backend Engineer",
        company: "ACME",
        location: "Lusaka",
        score: 82,
        top_matched_skills: ["python", "fastapi", "sql"],
      }),
    );
    expect(satoriMultiChildViolations(el)).toEqual([]);
  });

  it("site card is clean", () => {
    expect(satoriMultiChildViolations(buildSiteOgImageElement())).toEqual([]);
  });
});
