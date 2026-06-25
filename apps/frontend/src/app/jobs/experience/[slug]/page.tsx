import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { getSeoExperience, SEO_EXPERIENCE_LEVELS } from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

interface Props {
  params: { slug: string };
}

export const revalidate = 3600;

export function generateStaticParams() {
  return SEO_EXPERIENCE_LEVELS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getSeoExperience(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/jobs/experience/${hub.slug}`,
  });
}

export default function ExperienceJobsPage({ params }: Props) {
  const hub = getSeoExperience(params.slug);
  if (!hub) notFound();

  return (
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
