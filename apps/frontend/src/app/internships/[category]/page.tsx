import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import {
  getInternshipCategoryHub,
  INTERNSHIP_CATEGORY_HUBS,
} from "@/lib/seo/internships";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../jobs/JobsPageClient";

export const revalidate = 60;

interface Props {
  params: { category: string };
}

export function generateStaticParams() {
  return INTERNSHIP_CATEGORY_HUBS.map((hub) => ({ category: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getInternshipCategoryHub(params.category);
  if (!hub) {
    return pageMetadata({ title: "Internships", description: "Internships in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
    path: `/internships/${hub.slug}`,
  });
}

export default function InternshipCategoryPage({ params }: Props) {
  const category = getInternshipCategoryHub(params.category);
  if (!category) notFound();

  const hub = {
    kind: "opportunity" as const,
    slug: category.slug,
    title: category.title,
    description: category.description,
    keyword: category.title.toLowerCase(),
    filters: category.searchTerm
      ? [{ key: "q" as const, value: category.searchTerm }]
      : [{ key: "employment_type" as const, value: "internship" }],
  };

  return (
    <SeoHubShell hub={hub}>
      <Suspense fallback={null}>
        <JobsPageClient
          initialEmploymentType="internship"
          initialSearchQuery={category.searchTerm}
          initialSort="recent"
        />
      </Suspense>
    </SeoHubShell>
  );
}
