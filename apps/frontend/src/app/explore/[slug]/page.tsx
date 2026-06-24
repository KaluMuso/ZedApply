import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { getSeoCombo, SEO_COMBOS } from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../jobs/JobsPageClient";

interface Props {
  params: { slug: string };
}

export const revalidate = 3600;

export function generateStaticParams() {
  return SEO_COMBOS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getSeoCombo(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/explore/${hub.slug}`,
  });
}

export default function ExploreJobsPage({ params }: Props) {
  const hub = getSeoCombo(params.slug);
  if (!hub) notFound();

  return (
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
