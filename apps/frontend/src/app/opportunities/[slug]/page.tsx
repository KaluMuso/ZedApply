import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import {
  getSeoIntelligence,
  getSeoOpportunity,
  SEO_INTELLIGENCE_PAGES,
  SEO_OPPORTUNITY_TYPES,
} from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../jobs/JobsPageClient";

interface Props {
  params: { slug: string };
}

export const revalidate = 1800;

const ALL_OPPORTUNITY_SLUGS = [
  ...SEO_OPPORTUNITY_TYPES.map((hub) => hub.slug),
  ...SEO_INTELLIGENCE_PAGES.map((hub) => hub.slug),
];

export function generateStaticParams() {
  return ALL_OPPORTUNITY_SLUGS.map((slug) => ({ slug }));
}

function resolveHub(slug: string) {
  return getSeoOpportunity(slug) ?? getSeoIntelligence(slug);
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = resolveHub(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Opportunities", description: "Opportunities in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/opportunities/${hub.slug}`,
  });
}

export default function OpportunityPage({ params }: Props) {
  const hub = resolveHub(params.slug);
  if (!hub) notFound();

  if (hub.slug === "tenders") {
    return (
      <SeoHubShell hub={hub}>
        <div className="mx-auto max-w-6xl px-4 py-6">
          <p className="text-sm text-muted-foreground">
            Browse live procurement tenders on our dedicated tenders board.
          </p>
          <a href="/tenders" className="mt-4 inline-block text-sm font-medium text-green-700 hover:underline">
            View all tenders →
          </a>
        </div>
      </SeoHubShell>
    );
  }

  return (
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
