import type { Metadata } from "next";
import { notFound } from "next/navigation";
import type { Job, JobListResponse } from "@/lib/api";
import {
  buildCanonicalUrl,
  SITE_NAME,
  SITE_OG_IMAGE_PATH,
} from "@/lib/site-metadata";
import {
  categoryPageDescription,
  categoryPageTitle,
  getCategoryLanding,
  SEO_CATEGORY_LANDINGS,
} from "@/lib/seo-landing-pages";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { CATEGORY_HUBS, getCategoryHub } from "@/lib/seo/registry";
import JobsPageClient from "../../JobsPageClient";

interface Props {
  params: { slug: string };
}

export function generateStaticParams() {
  return CATEGORY_HUBS.map((hub) => ({ slug: hub.slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const hub = getCategoryHub(params.slug);
  if (!hub) {
    return { title: "Category not found", robots: { index: false, follow: false } };
  }

  const title = hub.title;
  const description = hub.description;
  const url = buildCanonicalUrl(`/jobs/category/${hub.slug}`);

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


export default function CategoryJobsPage({ params }: Props) {
  const legacyHub = getCategoryHub(params.slug);
  if (!legacyHub) notFound();

  const filters =
    legacyHub.filterKey === "q"
      ? [{ key: "q" as const, value: legacyHub.filterValue }]
      : legacyHub.filterKey === "employment_type"
        ? [{ key: "employment_type" as const, value: legacyHub.filterValue }]
        : [{ key: "work_arrangement" as const, value: legacyHub.filterValue }];

  const hub = {
    kind: "industry" as const,
    slug: legacyHub.slug,
    title: legacyHub.title,
    description: legacyHub.description,
    keyword: legacyHub.title.toLowerCase(),
    filters,
  };

  return (
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient {...hubFiltersToJobsState(hub.filters)} />
      </Suspense>
    </SeoHubShell>
  );
}
