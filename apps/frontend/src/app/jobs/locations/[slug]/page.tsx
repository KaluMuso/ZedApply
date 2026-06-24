import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { SeoJobsLanding } from "@/components/seo/SeoJobsLanding";
import { pageMetadata } from "@/lib/site-metadata";
import {
  SEO_LOCATIONS,
  getSeoLocation,
  locationJobsUrl,
} from "@/lib/seo-locations";
import { SEO_CATEGORIES } from "@/lib/seo-categories";

export function generateStaticParams() {
  return SEO_LOCATIONS.map((loc) => ({ slug: loc.slug }));
}

export async function generateMetadata({
  params,
}: {
  params: { slug: string };
}): Promise<Metadata> {
  const loc = getSeoLocation(params.slug);
  if (!loc) return {};
  const title = `Jobs in ${loc.name}`;
  const description = `Browse ${loc.name} job openings across Zambia. AI-matched roles updated daily on Zed Apply.`;
  return pageMetadata({ title, description });
}

export default function LocationJobsPage({
  params,
}: {
  params: { slug: string };
}) {
  const loc = getSeoLocation(params.slug);
  if (!loc) notFound();

  const jobsUrl = locationJobsUrl(loc.slug);
  const fetchParams: Record<string, string> =
    loc.slug === "remote"
      ? { work_arrangement: "remote" }
      : { location: loc.name };

  const relatedLinks = [
    ...SEO_LOCATIONS.filter((l) => l.slug !== loc.slug)
      .slice(0, 5)
      .map((l) => ({
        href: `/jobs/locations/${l.slug}`,
        label: `Jobs in ${l.name}`,
      })),
    ...SEO_CATEGORIES.slice(0, 3).map((c) => ({
      href: `/jobs/categories/${c.slug}`,
      label: c.title,
    })),
  ];

  return (
    <SeoJobsLanding
      title={`Jobs in ${loc.name}`}
      description={`Find the latest job openings in ${loc.name}, ${loc.province}. Zed Apply matches your CV to roles across Zambia with AI-powered scoring and WhatsApp digests.`}
      jobsUrl={jobsUrl}
      fetchParams={fetchParams}
      relatedLinks={relatedLinks}
    />
  );
}
