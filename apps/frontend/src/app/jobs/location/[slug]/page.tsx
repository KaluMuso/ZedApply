import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { getSeoLocation, SEO_LOCATIONS } from "@/lib/seo/registry";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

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
  return SEO_LOCATIONS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getSeoLocation(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
  }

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

export default function LocationJobsPage({ params }: Props) {
  const hub = getSeoLocation(params.slug);
  if (!hub) notFound();

  return (
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
