import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { CATEGORY_HUBS, getCategoryHub } from "@/lib/seo-hubs";
import { pageMetadata } from "@/lib/site-metadata";
import JobsPageClient from "../../JobsPageClient";

interface Props {
  params: { slug: string };
}

export function generateStaticParams() {
  return CATEGORY_HUBS.map((hub) => ({ slug: hub.slug }));
}

export function generateMetadata({ params }: Props): Metadata {
  const hub = getCategoryHub(params.slug);
  if (!hub) {
    return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
  }
  return pageMetadata({
    title: hub.title,
    description: hub.description,
  });
}

export default function CategoryJobsPage({ params }: Props) {
  const hub = getCategoryHub(params.slug);
  if (!hub) notFound();

  const jsonLd = {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: hub.title,
    description: hub.description,
    url: `https://www.zedapply.com/jobs/category/${hub.slug}`,
  };

  const initialFilters =
    hub.slug === "fastest-closing-jobs"
      ? { initialSort: "closing" as const }
      : hub.slug === "top-jobs-today"
        ? { initialSort: "recent" as const }
        : hub.filterKey === "q"
          ? { initialSearchQuery: hub.filterValue }
          : hub.filterKey === "employment_type"
            ? { initialEmploymentType: hub.filterValue as "internship" }
            : { initialWorkArrangement: hub.filterValue as "remote" };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <div className="mx-auto max-w-6xl px-4 pt-6">
        <h1 className="text-2xl font-semibold tracking-tight">{hub.title}</h1>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">{hub.description}</p>
      </div>
      <Suspense fallback={null}>
        <JobsPageClient {...initialFilters} />
      </Suspense>
    </>
  );
}
