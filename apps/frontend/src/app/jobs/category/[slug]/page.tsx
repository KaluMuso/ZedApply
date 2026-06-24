import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { CATEGORY_HUBS, getCategoryHub } from "@/lib/seo-hubs";
import { buildJobsFilterProps } from "@/lib/seo/filters";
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
  const hub = getCategoryHub(params.slug);
  if (!hub) notFound();

  const path = `/jobs/category/${hub.slug}`;

  const filterOverrides =
    hub.slug === "fastest-closing-jobs"
      ? buildJobsFilterProps({ sort: "closing" })
      : hub.slug === "top-jobs-today"
        ? buildJobsFilterProps({ sort: "recent" })
        : hub.filterKey === "q"
          ? buildJobsFilterProps({ searchTerm: hub.filterValue })
          : hub.filterKey === "employment_type"
            ? buildJobsFilterProps({
                employmentType: hub.filterValue as "internship",
              })
            : buildJobsFilterProps({
                workArrangement: hub.filterValue as "remote",
              });

  return (
    <SeoHubShell
      title={hub.title}
      description={hub.description}
      path={path}
      breadcrumbs={[
        { name: "Home", path: "/" },
        { name: "Jobs", path: "/jobs" },
        { name: hub.title, path },
      ]}
    >
      <Suspense fallback={null}>
        <JobsPageClient {...filterOverrides} />
      </Suspense>
    </SeoHubShell>
  );
}
