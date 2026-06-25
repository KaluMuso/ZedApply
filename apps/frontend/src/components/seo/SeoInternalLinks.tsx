import Link from "next/link";
import { SEO_INDUSTRIES } from "@/lib/seo/industries";
import { SEO_LOCATIONS } from "@/lib/seo/locations";
import type { SeoIndustryHub, SeoLocationHub } from "@/lib/seo/types";

interface SeoInternalLinksProps {
  locationSlug?: string;
  industrySlug?: string;
  maxLinks?: number;
}

function industryLabel(ind: SeoIndustryHub): string {
  return ind.title.replace(/ Jobs Zambia$/i, "").replace(/ Zambia$/i, "");
}

function locationLabel(loc: SeoLocationHub): string {
  return loc.filterValue;
}

/** Cross-link related location and industry hub pages. */
export function SeoInternalLinks({
  locationSlug,
  industrySlug,
  maxLinks = 12,
}: SeoInternalLinksProps) {
  const links: Array<{ href: string; label: string }> = [];

  if (locationSlug && industrySlug) {
    const locName =
      SEO_LOCATIONS.find((l) => l.slug === locationSlug)?.filterValue ?? locationSlug;
    const indName =
      SEO_INDUSTRIES.find((i) => i.slug === industrySlug)?.title.replace(
        / Jobs Zambia$/i,
        "",
      ) ?? industrySlug;

    const otherIndustries = SEO_INDUSTRIES.filter((i) => i.slug !== industrySlug)
      .slice(0, 6)
      .map((ind) => ({
        href: `/jobs/${locationSlug}/${ind.slug}`,
        label: `${industryLabel(ind)} in ${locName}`,
      }));
    const indTitle =
      SEO_INDUSTRIES.find((i) => i.slug === industrySlug)?.title ?? industrySlug;
    const otherLocations = SEO_LOCATIONS.filter((l) => l.slug !== locationSlug)
      .slice(0, 6)
      .map((loc) => ({
        href: `/jobs/${loc.slug}/${industrySlug}`,
        label: `${indName} in ${locationLabel(loc)}`,
      }));
    links.push(...otherIndustries, ...otherLocations);
  } else if (locationSlug) {
    links.push(
      ...SEO_INDUSTRIES.slice(0, maxLinks).map((ind) => ({
        href: `/jobs/${locationSlug}/${ind.slug}`,
        label: `${industryLabel(ind)} jobs`,
      })),
    );
  } else if (industrySlug) {
    links.push(
      ...SEO_LOCATIONS.slice(0, maxLinks).map((loc) => ({
        href: `/jobs/${loc.slug}/${industrySlug}`,
        label: `Jobs in ${locationLabel(loc)}`,
      })),
    );
  } else {
    links.push(
      ...SEO_LOCATIONS.slice(0, 6).map((loc) => ({
        href: `/jobs/location/${loc.slug}`,
        label: `Jobs in ${locationLabel(loc)}`,
      })),
      ...SEO_INDUSTRIES.slice(0, 6).map((ind) => ({
        href: `/jobs/lusaka/${ind.slug}`,
        label: `${industryLabel(ind)} jobs Lusaka`,
      })),
    );
  }

  const visible = links.slice(0, maxLinks);
  if (visible.length === 0) return null;

  return (
    <nav
      className="mx-auto max-w-6xl px-4 pb-8"
      aria-label="Related job searches"
    >
      <h2 className="text-sm font-semibold tracking-tight">Related searches</h2>
      <ul className="mt-3 flex flex-wrap gap-2">
        {visible.map((link) => (
          <li key={link.href}>
            <Link
              href={link.href}
              className="inline-block rounded-full border px-3 py-1.5 text-xs transition-colors hover:underline"
              style={{ borderColor: "var(--line)", color: "var(--ink-2)" }}
            >
              {link.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
