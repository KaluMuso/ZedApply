import type { Metadata } from "next";
import { notFound } from "next/navigation";
import type { Job, JobListResponse } from "@/lib/api";
import { SeoJobsFeedClient } from "@/components/jobs/SeoJobsFeedClient";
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
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface PageParams {
  params: { slug: string };
}

async function fetchCategoryJobs(skill: string, page = 1): Promise<JobListResponse | null> {
  try {
    const query = new URLSearchParams({
      skills: skill,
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
  return SEO_CATEGORY_LANDINGS.map((entry) => ({ slug: entry.slug }));
}

export async function generateMetadata({ params }: PageParams): Promise<Metadata> {
  const landing = getCategoryLanding(params.slug);
  if (!landing) {
    return { title: "Category not found", robots: { index: false, follow: false } };
  }

  const title = categoryPageTitle(landing.label);
  const description = categoryPageDescription(landing);
  const url = buildCanonicalUrl(`/jobs/category/${landing.slug}`);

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

export default async function CategoryJobsPage({ params }: PageParams) {
  const landing = getCategoryLanding(params.slug);
  if (!landing) {
    notFound();
  }

  const data = await fetchCategoryJobs(landing.skill);
  const jobs: Job[] = data?.jobs ?? [];

  return (
    <SeoJobsFeedClient
      title={categoryPageTitle(landing.label)}
      subtitle={categoryPageDescription(landing)}
      filter={{ type: "category", value: landing.skill }}
      initialJobs={jobs}
      initialTotal={data?.total ?? jobs.length}
      initialPage={data?.page ?? 1}
      initialPages={data?.pages ?? 1}
      browseHref={`/jobs?skills=${encodeURIComponent(landing.skill)}`}
    />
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
