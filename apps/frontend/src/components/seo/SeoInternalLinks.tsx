import Link from "next/link";
import { SEO_INDUSTRIES } from "@/lib/seo/industries";
import { SEO_LOCATIONS } from "@/lib/seo/locations";

interface SeoInternalLinksProps {
  locationSlug?: string;
  industrySlug?: string;
  maxLinks?: number;
}

/** Cross-link related location and industry hub pages. */
export function SeoInternalLinks({
  locationSlug,
  industrySlug,
  maxLinks = 12,
}: SeoInternalLinksProps) {
  const links: Array<{ href: string; label: string }> = [];

  if (locationSlug && industrySlug) {
    const otherIndustries = SEO_INDUSTRIES.filter((i) => i.slug !== industrySlug)
      .slice(0, 6)
      .map((ind) => ({
        href: `/jobs/${locationSlug}/${ind.slug}`,
        label: `${ind.name} in ${SEO_LOCATIONS.find((l) => l.slug === locationSlug)?.name ?? locationSlug}`,
      }));
    const otherLocations = SEO_LOCATIONS.filter((l) => l.slug !== locationSlug)
      .slice(0, 6)
      .map((loc) => ({
        href: `/jobs/${loc.slug}/${industrySlug}`,
        label: `${SEO_INDUSTRIES.find((i) => i.slug === industrySlug)?.name ?? industrySlug} in ${loc.name}`,
      }));
    links.push(...otherIndustries, ...otherLocations);
  } else if (locationSlug) {
    links.push(
      ...SEO_INDUSTRIES.slice(0, maxLinks).map((ind) => ({
        href: `/jobs/${locationSlug}/${ind.slug}`,
        label: `${ind.name} jobs`,
      })),
    );
  } else if (industrySlug) {
    links.push(
      ...SEO_LOCATIONS.slice(0, maxLinks).map((loc) => ({
        href: `/jobs/${loc.slug}/${industrySlug}`,
        label: `Jobs in ${loc.name}`,
      })),
    );
  } else {
    links.push(
      ...SEO_LOCATIONS.slice(0, 6).map((loc) => ({
        href: `/jobs/location/${loc.slug}`,
        label: `Jobs in ${loc.name}`,
      })),
      ...SEO_INDUSTRIES.slice(0, 6).map((ind) => ({
        href: `/jobs/lusaka/${ind.slug}`,
        label: `${ind.name} jobs Lusaka`,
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
