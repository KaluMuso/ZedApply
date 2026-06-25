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

export function generateStaticParams() {
  return SEO_LOCATIONS.map((hub) => ({ slug: hub.slug }));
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
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
