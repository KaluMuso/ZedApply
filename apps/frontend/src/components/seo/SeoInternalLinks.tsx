import Link from "next/link";
import { SEO_INDUSTRIES } from "@/lib/seo/industries";
import { SEO_LOCATIONS } from "@/lib/seo/locations";

interface SeoInternalLinksProps {
  locationSlug?: string;
  industrySlug?: string;
  maxLinks?: number;
}

function industryLabel(title: string): string {
  return title.replace(" Zambia", "");
}

function locationLabel(title: string): string {
  return title.replace("Jobs in ", "");
}

/** Cross-link related location and industry hub pages. */
export function SeoInternalLinks({
  locationSlug,
  industrySlug,
  maxLinks = 12,
}: SeoInternalLinksProps) {
  const links: Array<{ href: string; label: string }> = [];

  if (locationSlug && industrySlug) {
    const locTitle =
      SEO_LOCATIONS.find((l) => l.slug === locationSlug)?.title ?? locationSlug;
    const otherIndustries = SEO_INDUSTRIES.filter((i) => i.slug !== industrySlug)
      .slice(0, 6)
      .map((ind) => ({
        href: `/jobs/${locationSlug}/${ind.slug}`,
        label: `${industryLabel(ind.title)} in ${locationLabel(locTitle)}`,
      }));
    const indTitle =
      SEO_INDUSTRIES.find((i) => i.slug === industrySlug)?.title ?? industrySlug;
    const otherLocations = SEO_LOCATIONS.filter((l) => l.slug !== locationSlug)
      .slice(0, 6)
      .map((loc) => ({
        href: `/jobs/${loc.slug}/${industrySlug}`,
        label: `${industryLabel(indTitle)} in ${locationLabel(loc.title)}`,
      }));
    links.push(...otherIndustries, ...otherLocations);
  } else if (locationSlug) {
    links.push(
      ...SEO_INDUSTRIES.slice(0, maxLinks).map((ind) => ({
        href: `/jobs/${locationSlug}/${ind.slug}`,
        label: `${industryLabel(ind.title)} jobs`,
      })),
    );
  } else if (industrySlug) {
    links.push(
      ...SEO_LOCATIONS.slice(0, maxLinks).map((loc) => ({
        href: `/jobs/${loc.slug}/${industrySlug}`,
        label: `Jobs in ${locationLabel(loc.title)}`,
      })),
    );
  } else {
    links.push(
      ...SEO_LOCATIONS.slice(0, 6).map((loc) => ({
        href: `/jobs/location/${loc.slug}`,
        label: `Jobs in ${locationLabel(loc.title)}`,
      })),
      ...SEO_INDUSTRIES.slice(0, 6).map((ind) => ({
        href: `/jobs/lusaka/${ind.slug}`,
        label: `${industryLabel(ind.title)} jobs Lusaka`,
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
