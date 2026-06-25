import Link from "next/link";
import {
  SEO_COMBOS,
  SEO_EXPERIENCE_LEVELS,
  SEO_INDUSTRIES,
  SEO_INTELLIGENCE_PAGES,
  SEO_LOCATIONS,
  hubPath,
  type SeoHub,
} from "@/lib/seo/registry";

interface SeoHubLinksProps {
  currentHub?: SeoHub;
  path: string;
}

function topLinks<T extends { slug: string; title: string }>(
  items: T[],
  buildPath: (item: T) => string,
  currentSlug?: string,
  limit = 8,
) {
  return items
    .filter((item) => item.slug !== currentSlug)
    .slice(0, limit)
    .map((item) => ({
      href: buildPath(item),
      label: item.title,
    }));
}

/** Cross-links between related SEO hubs to strengthen crawl depth. */
export function SeoHubLinks({ currentHub, path }: SeoHubLinksProps) {
  const locationLinks = topLinks(
    SEO_LOCATIONS,
    (item) => `/jobs/location/${item.slug}`,
    currentHub?.kind === "location" ? currentHub.slug : undefined,
  );

  const industryLinks = topLinks(
    SEO_INDUSTRIES,
    (item) => `/jobs/industry/${item.slug}`,
    currentHub?.kind === "industry" ? currentHub.slug : undefined,
  );

  const intelligenceLinks = topLinks(
    SEO_INTELLIGENCE_PAGES,
    (item) => `/opportunities/${item.slug}`,
    currentHub?.kind === "intelligence" ? currentHub.slug : undefined,
    5,
  );

  const comboLinks =
    currentHub?.kind === "location"
      ? SEO_COMBOS.filter((hub) => hub.locationSlug === currentHub.slug)
          .slice(0, 6)
          .map((hub) => ({ href: hubPath(hub), label: hub.title }))
      : currentHub?.kind === "industry"
        ? SEO_COMBOS.filter((hub) => hub.industrySlug === currentHub.slug)
            .slice(0, 6)
            .map((hub) => ({ href: hubPath(hub), label: hub.title }))
        : [];

  const experienceLinks = topLinks(
    SEO_EXPERIENCE_LEVELS,
    (item) => `/jobs/experience/${item.slug}`,
    currentHub?.kind === "experience" ? currentHub.slug : undefined,
    5,
  );

  const sections = [
    { title: "Browse by location", links: locationLinks },
    { title: "Browse by industry", links: industryLinks },
    { title: "Popular collections", links: intelligenceLinks },
    { title: "Work style", links: experienceLinks },
    ...(comboLinks.length > 0
      ? [{ title: "Related searches", links: comboLinks }]
      : []),
  ].filter((section) => section.links.length > 0);

  if (sections.length === 0) return null;

  return (
    <section
      className="mx-auto max-w-6xl px-4 py-10"
      aria-label="Related job searches"
    >
      <h2 className="text-lg font-semibold tracking-tight">Explore more opportunities</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Related searches on {path.includes("/opportunities") ? "ZedApply" : "ZedApply"} to help you discover roles faster.
      </p>
      <div className="mt-6 grid gap-8 md:grid-cols-2 lg:grid-cols-3">
        {sections.map((section) => (
          <div key={section.title}>
            <h3 className="text-sm font-medium text-foreground">{section.title}</h3>
            <ul className="mt-3 space-y-2">
              {section.links.map((link) => (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    className="text-sm text-muted-foreground transition-colors hover:text-foreground hover:underline"
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </section>
  );
}
