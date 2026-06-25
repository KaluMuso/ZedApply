import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { buildJobsFilterProps } from "@/lib/seo/filters";
import { getNationwideHub, NATIONWIDE_HUBS } from "@/lib/seo/nationwide";
import type { SeoIntelligenceHub } from "@/lib/seo/types";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

export const revalidate = 60;

interface Props {
  params: { slug: string };
}

function toIntelligenceHub(
  hub: NonNullable<ReturnType<typeof getNationwideHub>>,
): SeoIntelligenceHub {
  const filters = [];
  if (hub.searchTerm) filters.push({ key: "q" as const, value: hub.searchTerm });
  if (hub.employmentType) {
    filters.push({ key: "employment_type" as const, value: hub.employmentType });
  }
  if (hub.workArrangement) {
    filters.push({ key: "work_arrangement" as const, value: hub.workArrangement });
  }
  if (hub.sort) filters.push({ key: "sort" as const, value: hub.sort });
  return {
    kind: "intelligence",
    slug: hub.slug,
    title: hub.title,
    description: hub.description,
    keyword: hub.searchTerm ?? hub.slug,
    filters,
  };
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
      hub={toIntelligenceHub(hub)}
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
