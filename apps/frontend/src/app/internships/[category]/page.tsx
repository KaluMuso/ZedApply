import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import {
  getInternshipCategoryHub,
  INTERNSHIP_CATEGORY_HUBS,
} from "@/lib/seo/internships";
import type { SeoOpportunityHub } from "@/lib/seo/types";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../jobs/JobsPageClient";

export const revalidate = 60;

interface Props {
  params: { category: string };
}

function toOpportunityHub(
  hub: NonNullable<ReturnType<typeof getInternshipCategoryHub>>,
): SeoOpportunityHub {
  return {
    kind: "opportunity",
    slug: hub.slug,
    title: hub.title,
    description: hub.description,
    keyword: hub.searchTerm ?? hub.slug,
    filters: [
      { key: "employment_type", value: "internship" },
      ...(hub.searchTerm ? [{ key: "q" as const, value: hub.searchTerm }] : []),
    ],
  };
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

  const shellHub = toOpportunityHub(category);

  return (
    <SeoHubShell
      hub={shellHub}
      breadcrumbs={[
        { name: "Home", path: "/" },
        { name: "Internships", path: "/internships" },
        { name: category.title, path: `/internships/${category.slug}` },
      ]}
    >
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
