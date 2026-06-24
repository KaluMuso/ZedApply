import type { Metadata } from "next";
import { buildOrganizationJsonLd } from "@/lib/company-jsonld";
import type { CompanyJobsResponse } from "@/lib/companies-api";
import { buildCanonicalUrl, SITE_NAME, SITE_OG_IMAGE_PATH } from "@/lib/site-metadata";
import CompanyDetailClient from "./CompanyDetailClient";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

interface PageParams {
  params: { slug: string };
}

async function fetchCompanyJobs(slug: string): Promise<CompanyJobsResponse | null> {
  try {
    const res = await fetch(`${API_BASE}/companies/${encodeURIComponent(slug)}/jobs`, {
      next: { revalidate: 3600 },
    });
    if (res.status === 404) return null;
    if (!res.ok) return null;
    return (await res.json()) as CompanyJobsResponse;
  } catch {
    return null;
  }
}

function companyMetaDescription(data: CompanyJobsResponse): string {
  const { company, open_count: openCount } = data;
  const parts = [
    company.name,
    company.industry,
    openCount > 0 ? `${openCount} open role${openCount === 1 ? "" : "s"}` : null,
    company.summary?.slice(0, 120),
    "Employer profile on Zed Apply",
  ].filter(Boolean);
  return parts.join(" · ").slice(0, 160);
}

export async function generateMetadata({ params }: PageParams): Promise<Metadata> {
  const data = await fetchCompanyJobs(params.slug);
  if (!data) {
    return {
      title: "Employer not found",
      robots: { index: false, follow: false },
    };
  }

  const { company } = data;
  const pageTitle = `Jobs at ${company.name}`;
  const description = companyMetaDescription(data);
  const url = buildCanonicalUrl(`/companies/${company.slug}`);

  return {
    title: pageTitle,
    description,
    alternates: { canonical: url },
    openGraph: {
      type: "website",
      url,
      title: `${pageTitle} - ${SITE_NAME}`,
      description,
      siteName: SITE_NAME,
      images: [{ url: SITE_OG_IMAGE_PATH, width: 1200, height: 630 }],
    },
    twitter: {
      card: "summary_large_image",
      title: pageTitle,
      description,
      images: [SITE_OG_IMAGE_PATH],
    },
  };
}

export default async function CompanyDetailPage({ params }: PageParams) {
  const data = await fetchCompanyJobs(params.slug);
  const jsonLd = data ? buildOrganizationJsonLd(data.company) : null;

  return (
    <>
      {jsonLd ? (
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
        />
      ) : null}
      <CompanyDetailClient slug={params.slug} initialData={data} />
    </>
  );
}
