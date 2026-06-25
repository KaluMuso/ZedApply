import type { Metadata } from "next";
import { notFound } from "next/navigation";

import {
  buildCanonicalUrl,
  SITE_NAME,
  SITE_OG_IMAGE_PATH,
} from "@/lib/site-metadata";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { getSeoLocation, SEO_LOCATIONS } from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

interface PageParams {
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

export function generateMetadata({ params }: PageParams): Metadata {
  const hub = getSeoLocation(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
  }

  const title = hub.title;
  const description = hub.description;
  const url = buildCanonicalUrl(`/jobs/location/${hub.slug}`);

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

export default function LocationJobsPage({ params }: PageParams) {
  const hub = getSeoLocation(params.slug);
  if (!hub) {
    notFound();
  }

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
  );
}