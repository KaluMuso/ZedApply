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
  const hub = getInternshipCategoryHub(params.category);
  if (!hub) notFound();

  const path = `/internships/${hub.slug}`;

  return (
    <SeoHubShell
      title={hub.title}
      description={hub.description}
      path={path}
      breadcrumbs={[
        { name: "Home", path: "/" },
        { name: "Internships", path: "/internships" },
        { name: hub.title, path },
      ]}
    >
      <Suspense fallback={null}>
        <JobsPageClient
          initialEmploymentType="internship"
          initialSearchQuery={hub.searchTerm}
          initialSort="recent"
        />
      </Suspense>
    </SeoHubShell>
  );
}
