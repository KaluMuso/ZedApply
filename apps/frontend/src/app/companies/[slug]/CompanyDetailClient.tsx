"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Building2,
  ExternalLink,
  Globe,
  MapPin,
  Users,
} from "lucide-react";
import {
  companies as companiesApi,
  companyLogoUrl,
  type CompanyJobsResponse,
  type CompanyPublic,
  SIZE_BAND_LABEL,
} from "@/lib/companies-api";
import { ApiError, type Job } from "@/lib/api";
import { JobCard } from "@/components/JobCard";
import { Avatar } from "@/components/ui/Avatar";

interface Props {
  slug: string;
  /** When set, the server already fetched company + jobs (SSR). `null` = 404. */
  initialData?: CompanyJobsResponse | null;
}

const NOT_FOUND_MESSAGE =
  "This employer isn't in our directory yet. We're adding more daily — check back soon.";

function CompanyJobsSection({
  title,
  emptyHint,
  jobs,
}: {
  title: string;
  emptyHint: string;
  jobs: Job[];
}) {
  return (
    <div className="rounded-2xl border bg-card p-6 mb-6">
      <div className="flex items-center justify-between gap-2 mb-4">
        <h2 className="font-semibold text-base">{title}</h2>
        <span className="text-xs text-muted-foreground tabular-nums">
          {jobs.length}
        </span>
      </div>
      {jobs.length === 0 ? (
        <p className="text-sm text-muted-foreground">{emptyHint}</p>
      ) : (
        <div className="space-y-3">
          {jobs.map((job) => (
            <JobCard
              key={job.id}
              id={job.id}
              title={job.title}
              company={job.company}
              companySlug={job.company_slug}
              location={job.location}
              skills={job.skills}
              closingDate={job.closing_date}
              postedAt={job.posted_at}
              salaryMin={job.salary_min}
              salaryMax={job.salary_max}
              employmentType={job.employment_type}
              workArrangement={job.work_arrangement}
              hybridDaysPerWeek={job.hybrid_days_per_week}
              payFrequency={job.pay_frequency}
              requiresZaqa={job.requires_zaqa}
              listingClosed={job.visibility_status !== "open"}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function CompanyLogo({ company }: { company: CompanyPublic }) {
  const logo = companyLogoUrl(company.logo_storage_path);
  if (logo) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src={logo}
        alt={`${company.name} logo`}
        width={56}
        height={56}
        className="h-14 w-14 rounded-xl object-contain border bg-background shrink-0"
      />
    );
  }
  return <Avatar name={company.name} size={56} />;
}

// Inline Facebook icon — lucide-react in our version doesn't export Facebook.
// Path data from Simple Icons (CC0).
function FacebookIcon({ className }: { className?: string }) {
  return (
    <svg
      role="img"
      viewBox="0 0 24 24"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z" />
    </svg>
  );
}

// Inline LinkedIn icon — lucide-react in our version doesn't export LinkedIn.
function LinkedinIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-4 0v7h-4v-7a6 6 0 0 1 6-6z" />
      <rect width="4" height="12" x="2" y="9" />
      <circle cx="4" cy="4" r="2" />
    </svg>
  );
}

export default function CompanyDetailClient({ slug, initialData }: Props) {
  const serverLoaded = initialData !== undefined;
  const [company, setCompany] = useState<CompanyPublic | null>(
    initialData?.company ?? null,
  );
  const [openJobs, setOpenJobs] = useState<Job[]>(initialData?.open_jobs ?? []);
  const [closedJobs, setClosedJobs] = useState<Job[]>(
    initialData?.closed_jobs ?? [],
  );
  const [loading, setLoading] = useState(!serverLoaded);
  const [error, setError] = useState<string | null>(
    initialData === null ? NOT_FOUND_MESSAGE : null,
  );

  const fetchDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await companiesApi.jobs(slug);
      setCompany(data.company);
      setOpenJobs(data.open_jobs);
      setClosedJobs(data.closed_jobs);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError(NOT_FOUND_MESSAGE);
      } else {
        setError((err as Error).message ?? "Failed to load company.");
      }
    } finally {
      setLoading(false);
    }
  }, [slug]);

  useEffect(() => {
    if (serverLoaded) return;
    void fetchDetail();
  }, [fetchDetail, serverLoaded]);

  if (loading) {
    return (
      <div className="container mx-auto max-w-4xl py-12 px-4">
        <div className="h-8 w-2/3 bg-muted animate-pulse rounded mb-4" />
        <div className="h-4 w-1/3 bg-muted animate-pulse rounded mb-8" />
        <div className="h-40 bg-muted animate-pulse rounded-xl" />
      </div>
    );
  }

  if (error || !company) {
    return (
      <div className="container mx-auto max-w-3xl py-12 px-4">
        <Link
          href="/companies"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:underline mb-4"
        >
          <ArrowLeft className="h-3 w-3" /> Back to employers
        </Link>
        <div className="rounded-xl border bg-card p-6">
          <p className="text-base font-medium mb-1">Employer not found</p>
          <p className="text-sm text-muted-foreground">{error}</p>
        </div>
      </div>
    );
  }

  const sizeLabel =
    company.employee_count_band !== "unknown"
      ? SIZE_BAND_LABEL[company.employee_count_band]
      : company.raw_employee_count;
  const isNationwide = company.provinces.length >= 10;

  return (
    <div className="container mx-auto max-w-4xl py-8 px-4">
      <Link
        href="/companies"
        className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:underline mb-4"
      >
        <ArrowLeft className="h-3 w-3" /> Back to employers
      </Link>

      {/* Header */}
      <div className="rounded-2xl border bg-card p-6 sm:p-8 mb-6">
        <div className="flex items-start gap-4">
          <CompanyLogo company={company} />
          <div className="min-w-0 flex-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight leading-snug">
              {company.name}
            </h1>
            {company.industry ? (
              <p className="text-sm text-muted-foreground mt-2">
                {company.industry}
              </p>
            ) : null}
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
          {sizeLabel ? (
            <span className="inline-flex items-center gap-1 rounded-md bg-muted px-2 py-1 text-foreground/70">
              <Users className="h-3 w-3" />
              {sizeLabel}
            </span>
          ) : null}
          {company.provinces.length > 0 ? (
            <span className="inline-flex items-center gap-1 rounded-md bg-muted px-2 py-1 text-foreground/70">
              <MapPin className="h-3 w-3" />
              {isNationwide
                ? "All 10 provinces"
                : company.provinces.join(", ")}
            </span>
          ) : null}
          {company.vacancy_frequency ? (
            <span className="inline-flex items-center gap-1 rounded-md bg-muted px-2 py-1 text-foreground/70">
              <Building2 className="h-3 w-3" />
              {company.vacancy_frequency} hiring frequency
            </span>
          ) : null}
        </div>
      </div>

      {/* Summary */}
      {company.summary ? (
        <div className="rounded-2xl border bg-card p-6 mb-6">
          <h2 className="font-semibold text-base mb-3">About</h2>
          <p className="text-sm whitespace-pre-wrap leading-relaxed text-foreground/80">
            {company.summary}
          </p>
        </div>
      ) : null}

      {/* Open roles */}
      <CompanyJobsSection
        title="Open roles"
        emptyHint={`No open roles listed for ${company.name} right now. Check back soon.`}
        jobs={openJobs}
      />

      {/* Closed roles */}
      {closedJobs.length > 0 ? (
        <CompanyJobsSection
          title="Recently closed roles"
          emptyHint=""
          jobs={closedJobs}
        />
      ) : null}

      {/* Footprint */}
      <div className="rounded-2xl border bg-card p-6 mb-6 grid grid-cols-2 sm:grid-cols-3 gap-5">
        <div>
          <div className="text-[11px] uppercase tracking-wide text-muted-foreground font-medium">
            Application
          </div>
          <div className="text-sm mt-0.5">
            {company.application_method ?? "—"}
          </div>
        </div>
        <div>
          <div className="text-[11px] uppercase tracking-wide text-muted-foreground font-medium">
            Hiring frequency
          </div>
          <div className="text-sm mt-0.5">{company.vacancy_frequency ?? "—"}</div>
        </div>
        {company.districts.length > 0 ? (
          <div className="col-span-2 sm:col-span-3">
            <div className="text-[11px] uppercase tracking-wide text-muted-foreground font-medium">
              Districts
            </div>
            <div className="text-sm mt-0.5">{company.districts.join(", ")}</div>
          </div>
        ) : null}
      </div>

      {/* Social + web links */}
      {company.website || company.linkedin_url || company.facebook_url ? (
        <div className="rounded-2xl border bg-card p-6 mb-6">
          <h2 className="font-semibold text-base mb-3">Links</h2>
          <ul className="space-y-2 text-sm">
            {company.website ? (
              <li>
                <a
                  href={company.website}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 underline underline-offset-4"
                >
                  <Globe className="h-4 w-4" /> Website
                  <ExternalLink className="h-3 w-3" />
                </a>
              </li>
            ) : null}
            {company.linkedin_url ? (
              <li>
                <a
                  href={company.linkedin_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 underline underline-offset-4"
                >
                  <LinkedinIcon className="h-4 w-4" /> LinkedIn
                  <ExternalLink className="h-3 w-3" />
                </a>
              </li>
            ) : null}
            {company.facebook_url ? (
              <li>
                <a
                  href={company.facebook_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 underline underline-offset-4"
                >
                  <FacebookIcon className="h-4 w-4" /> Facebook
                  <ExternalLink className="h-3 w-3" />
                </a>
              </li>
            ) : null}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
