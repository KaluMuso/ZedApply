import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { getLocationHub, LOCATION_HUBS } from "@/lib/seo-hubs";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

export const revalidate = 60;

interface Props {
  params: { slug: string };
}

export function generateStaticParams() {
  return LOCATION_HUBS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getLocationHub(params.slug);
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
  const hub = getLocationHub(params.slug);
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
        <JobsPageClient initialLocation={hub.filterValue} />
      </Suspense>
    </SeoHubShell>
  );
}
