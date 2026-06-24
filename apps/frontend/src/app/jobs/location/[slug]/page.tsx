import type { Metadata } from "next";
import { notFound } from "next/navigation";
<<<<<<< cursor/seo-canonical-fix-f0bc
import type { Job, JobListResponse } from "@/lib/api";
import { SeoJobsFeedClient } from "@/components/jobs/SeoJobsFeedClient";
import {
  buildCanonicalUrl,
  SITE_NAME,
  SITE_OG_IMAGE_PATH,
} from "@/lib/site-metadata";
import {
  getLocationLanding,
  locationPageDescription,
  locationPageTitle,
  SEO_LOCATION_LANDINGS,
} from "@/lib/seo-landing-pages";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface PageParams {
=======
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { getLocationHub, LOCATION_HUBS } from "@/lib/seo-hubs";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

export const revalidate = 60;

interface Props {
>>>>>>> master
  params: { slug: string };
}

async function fetchLocationJobs(location: string, page = 1): Promise<JobListResponse | null> {
  try {
    const query = new URLSearchParams({
      location,
      page: String(page),
      per_page: "20",
      sort: "recent",
    });
    const res = await fetch(`${API_BASE}/jobs?${query}`, { next: { revalidate: 3600 } });
    if (!res.ok) return null;
    return (await res.json()) as JobListResponse;
  } catch {
    return null;
  }
}

export function generateStaticParams() {
  return SEO_LOCATION_LANDINGS.map((entry) => ({ slug: entry.slug }));
}

export async function generateMetadata({ params }: PageParams): Promise<Metadata> {
  const landing = getLocationLanding(params.slug);
  if (!landing) {
    return { title: "Location not found", robots: { index: false, follow: false } };
  }
<<<<<<< cursor/seo-canonical-fix-f0bc

  const title = locationPageTitle(landing.label);
  const description = locationPageDescription(landing);
  const url = buildCanonicalUrl(`/jobs/location/${landing.slug}`);

  return {
    title,
    description,
    alternates: { canonical: url },
    openGraph: {
      type: "website",
      url,
      title: `${title} - ${SITE_NAME}`,
      description,
      siteName: SITE_NAME,
      images: [{ url: SITE_OG_IMAGE_PATH, width: 1200, height: 630 }],
    },
    twitter: {
      card: "summary_large_image",
      title,
      description,
      images: [SITE_OG_IMAGE_PATH],
    },
  };
}

export const revalidate = 3600;

export default async function LocationJobsPage({ params }: PageParams) {
  const landing = getLocationLanding(params.slug);
  if (!landing) {
    notFound();
  }

  const data = await fetchLocationJobs(landing.query);
  const jobs: Job[] = data?.jobs ?? [];

  return (
    <SeoJobsFeedClient
      title={locationPageTitle(landing.label)}
      subtitle={locationPageDescription(landing)}
      filter={{ type: "location", value: landing.query }}
      initialJobs={jobs}
      initialTotal={data?.total ?? jobs.length}
      initialPage={data?.page ?? 1}
      initialPages={data?.pages ?? 1}
      browseHref={`/jobs?location=${encodeURIComponent(landing.query)}`}
    />
=======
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
>>>>>>> master
  );
}
