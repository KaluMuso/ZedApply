import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import type { Job } from "@/lib/api";
import { SeoHubShell } from "@/components/seo/SeoHubShell";
import { Icon } from "@/components/ui/Icon";
import { formatSalary } from "@/components/jobs/jobDetailFormatters";
import { buildJobPostingJsonLd } from "@/lib/job-posting-jsonld";
import { isJobIdSlug } from "@/lib/job-slug";
import { buildMetaDescription } from "@/lib/seo/metaDescription";
import {
  buildLocationIndustryCombos,
  getLocationIndustryCombo,
} from "@/lib/seo/combos";
import { hubFiltersToJobsState } from "@/lib/seo/hub-filters";
import { getSeoIndustry } from "@/lib/seo/industries";
import { getSeoLocation } from "@/lib/seo/locations";
import { jobOgImageUrl, pageMetadata, SITE_URL } from "@/lib/site-metadata";
import { JobDetailClient } from "../[id]/JobDetailClient";
import JobsPageClient from "../JobsPageClient";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export const revalidate = 60;

interface Props {
  params: { slug: string[] };
}

async function fetchJob(id: string): Promise<Job | null> {
  try {
    const res = await fetch(`${API_BASE}/jobs/${encodeURIComponent(id)}`, {
      next: { revalidate: 60 },
    });
    if (!res.ok) return null;
    return (await res.json()) as Job;
  } catch {
    return null;
  }
}

function jobMetaDescription(job: Job): string {
  const salary = formatSalary(job.salary_min, job.salary_max);
  const parts = [
    job.title,
    job.company,
    job.location || "Zambia",
    salary ? `Salary ${salary}` : null,
    "Apply via ZedApply",
  ].filter(Boolean);
  return parts.join(" · ");
}

export function generateStaticParams() {
  return buildLocationIndustryCombos().map((combo) => ({
    slug: [combo.locationSlug, combo.industrySlug],
  }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const [first, second] = params.slug ?? [];

  if (first && !second && isJobIdSlug(first)) {
    const job = await fetchJob(first);
    if (!job) {
      return { title: "Job not found", robots: { index: false, follow: false } };
    }
    const pageTitle = `${job.title}${job.company ? ` at ${job.company}` : ""}`;
    // buildMetaDescription strips scraper markdown ("## Overview",
    // "**bold**") that WhatsApp previews were rendering verbatim.
    const description =
      buildMetaDescription(job.description) || jobMetaDescription(job);
    const url = `${SITE_URL}/jobs/${job.id}`;
    // Prefer the pre-rendered branded card (backend uploads it to the
    // public social-cards bucket and persists the URL on the job row) —
    // WhatsApp/Facebook then preview the same design the channels post.
    // Fall back to the dynamic OG endpoint for jobs without a card yet.
    const ogImage = job.social_card_url
      ? { url: job.social_card_url, width: 1080, height: 1080 }
      : { url: jobOgImageUrl(job.id), width: 1200, height: 630 };
    return {
      title: pageTitle,
      description,
      alternates: { canonical: url },
      openGraph: {
        type: "article",
        url,
        title: pageTitle,
        description,
        siteName: "ZedApply",
        images: [ogImage],
      },
      twitter: {
        card: "summary_large_image",
        title: pageTitle,
        description,
        images: [ogImage.url],
      },
    };
  }

  if (first && second) {
    const combo = getLocationIndustryCombo(first, second);
    if (!combo) {
      return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
    }
    return pageMetadata({
      title: combo.title,
      description: combo.description,
      path: combo.path,
    });
  }

  return pageMetadata({ title: "Jobs", description: "Jobs in Zambia" });
}

export default async function JobsSlugPage({ params }: Props) {
  const [first, second] = params.slug ?? [];

  if (first && !second && isJobIdSlug(first)) {
    const job = await fetchJob(first);
    if (!job) {
      return (
        <div className="max-w-[820px] mx-auto px-6 py-20 text-center">
          <div
            className="w-16 h-16 mx-auto mb-4 rounded-2xl flex items-center justify-center"
            style={{ border: "2px dashed var(--line-2)", color: "var(--muted)" }}
          >
            <Icon name="search" size={24} />
          </div>
          <h1 className="font-display text-3xl mb-2" style={{ letterSpacing: "-0.01em" }}>
            Job not found
          </h1>
          <p className="text-sm mb-6" style={{ color: "var(--muted)" }}>
            This listing may have been removed, closed, or never existed.
          </p>
          <Link href="/jobs" className="btn btn-primary btn-sm">
            <Icon name="arrowLeft" size={14} /> Browse open roles
          </Link>
        </div>
      );
    }

    const jsonLd = buildJobPostingJsonLd(job);
    return (
      <article className="max-w-6xl mx-auto px-2 sm:px-6 py-6 md:py-10">
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
        />
        <JobDetailClient job={job} />
      </article>
    );
  }

  if (first && second) {
    const combo = getLocationIndustryCombo(first, second);
    const loc = getSeoLocation(first);
    const ind = getSeoIndustry(second);
    if (!combo || !loc || !ind) notFound();

    const filters = hubFiltersToJobsState(combo.filters);

    return (
      <SeoHubShell
        hub={combo}
        breadcrumbs={[
          { name: "Home", path: "/" },
          { name: "Jobs", path: "/jobs" },
          { name: loc.title, path: `/jobs/location/${loc.slug}` },
          { name: ind.title, path: combo.path },
        ]}
      >
        <Suspense fallback={null}>
          <JobsPageClient {...filters} />
        </Suspense>
      </SeoHubShell>
    );
  }

  notFound();
}
