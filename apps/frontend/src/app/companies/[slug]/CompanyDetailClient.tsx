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
  type CompanyPublic,
  SIZE_BAND_LABEL,
} from "@/lib/companies-api";
import { ApiError } from "@/lib/api";

interface Props {
  slug: string;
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

export default function CompanyDetailClient({ slug }: Props) {
  const [company, setCompany] = useState<CompanyPublic | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchDetail = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await companiesApi.get(slug);
      setCompany(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError(
          "This employer isn't in our directory yet. We're adding more daily — check back soon.",
        );
      } else {
        setError((err as Error).message ?? "Failed to load company.");
      }
    } finally {
      setLoading(false);
    }
  }, [slug]);

  useEffect(() => {
    fetchDetail();
  }, [fetchDetail]);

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
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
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
