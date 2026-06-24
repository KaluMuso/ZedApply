import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { SeoJobsLanding } from "@/components/seo/SeoJobsLanding";
import { pageMetadata } from "@/lib/site-metadata";
import {
  SEO_CATEGORIES,
  getSeoCategory,
  categoryJobsUrl,
} from "@/lib/seo-categories";
import { SEO_LOCATIONS } from "@/lib/seo-locations";

export function generateStaticParams() {
  return SEO_CATEGORIES.map((cat) => ({ slug: cat.slug }));
}

export async function generateMetadata({
  params,
}: {
  params: { slug: string };
}): Promise<Metadata> {
  const cat = getSeoCategory(params.slug);
  if (!cat) return {};
  return pageMetadata({ title: cat.title, description: cat.description });
}

export default function CategoryJobsPage({
  params,
}: {
  params: { slug: string };
}) {
  const cat = getSeoCategory(params.slug);
  if (!cat) notFound();

  const jobsUrl = categoryJobsUrl(cat);
  const fetchParams: Record<string, string> = {};
  if (cat.search) fetchParams.search = cat.search;
  if (cat.employmentType) fetchParams.employment_type = cat.employmentType;
  if ("workArrangement" in cat && cat.workArrangement) {
    fetchParams.work_arrangement = cat.workArrangement;
  }

  const relatedLinks = [
    ...SEO_CATEGORIES.filter((c) => c.slug !== cat.slug)
      .slice(0, 4)
      .map((c) => ({
        href: `/jobs/categories/${c.slug}`,
        label: c.title,
      })),
    ...SEO_LOCATIONS.slice(0, 4).map((l) => ({
      href: `/jobs/locations/${l.slug}`,
      label: `Jobs in ${l.name}`,
    })),
  ];

  return (
    <SeoJobsLanding
      title={cat.title}
      description={cat.description}
      jobsUrl={jobsUrl}
      fetchParams={fetchParams}
      relatedLinks={relatedLinks}
    />
  );
}
