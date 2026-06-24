import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { buildJobsFilterProps } from "@/lib/seo/filters";
import { getNationwideHub, NATIONWIDE_HUBS } from "@/lib/seo/nationwide";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

export const revalidate = 60;

interface Props {
  params: { slug: string };
}

export function generateStaticParams() {
  return NATIONWIDE_HUBS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getNationwideHub(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs Zambia", description: "Jobs in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/jobs/zambia/${hub.slug}`,
  });
}

export default function NationwideJobsPage({ params }: Props) {
  const hub = getNationwideHub(params.slug);
  if (!hub) notFound();

  const path = `/jobs/zambia/${hub.slug}`;
  const filters = buildJobsFilterProps({
    searchTerm: hub.searchTerm,
    employmentType: hub.employmentType,
    workArrangement: hub.workArrangement,
    seniorityLevels: hub.seniorityLevels,
    hasSalary: hub.hasSalary,
    sort: hub.sort,
  });

  return (
    <SeoHubShell
      title={hub.title}
      description={hub.description}
      path={path}
      breadcrumbs={[
        { name: "Home", path: "/" },
        { name: "Jobs", path: "/jobs" },
        { name: "Zambia", path: "/jobs/zambia/ngo-jobs-zambia" },
        { name: hub.title, path },
      ]}
    >
      <Suspense fallback={null}>
        <JobsPageClient {...filters} />
      </Suspense>
    </SeoHubShell>
  );
}
