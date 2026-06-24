import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { getSeoLocation, SEO_LOCATIONS } from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

export const revalidate = 60;

interface Props {
  params: { slug: string };
}

export function generateStaticParams() {
  return SEO_LOCATIONS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getSeoLocation(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/jobs/location/${hub.slug}`,
  });
}

export default function LocationJobsPage({ params }: Props) {
  const hub = getSeoLocation(params.slug);
  if (!hub) notFound();

  const path = `/jobs/location/${hub.slug}`;

  return (
    <SeoHubShell
      title={hub.title}
      description={hub.description}
      path={path}
      locationSlug={hub.slug}
      breadcrumbs={[
        { name: "Home", path: "/" },
        { name: "Jobs", path: "/jobs" },
        { name: hub.title, path },
      ]}
    >
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
