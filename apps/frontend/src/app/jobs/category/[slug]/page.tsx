import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { CATEGORY_HUBS, getCategoryHub } from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

export const revalidate = 60;

interface Props {
  params: { slug: string };
}

export function generateStaticParams() {
  return CATEGORY_HUBS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getCategoryHub(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/jobs/category/${hub.slug}`,
  });
}

export default function CategoryJobsPage({ params }: Props) {
  const legacyHub = getCategoryHub(params.slug);
  if (!legacyHub) notFound();

  const filters =
    legacyHub.filterKey === "q"
      ? [{ key: "q" as const, value: legacyHub.filterValue }]
      : legacyHub.filterKey === "employment_type"
        ? [{ key: "employment_type" as const, value: legacyHub.filterValue }]
        : [{ key: "work_arrangement" as const, value: legacyHub.filterValue }];

  const hub = {
    kind: "industry" as const,
    slug: legacyHub.slug,
    title: legacyHub.title,
    description: legacyHub.description,
    keyword: legacyHub.title.toLowerCase(),
    filters,
  };

  return (
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
