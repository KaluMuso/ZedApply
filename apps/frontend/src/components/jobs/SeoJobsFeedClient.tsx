"use client";

import { useCallback, useState } from "react";
import Link from "next/link";
import { jobs as jobsApi, type Job } from "@/lib/api";
import { JobCard } from "@/components/JobCard";
import { Pagination } from "@/components/ui/Pagination";
import { EmptyState } from "@/components/shared/EmptyState";
import { Icon } from "@/components/ui/Icon";

export type SeoJobsFeedFilter =
  | { type: "location"; value: string }
  | { type: "category"; value: string };

type Props = {
  title: string;
  subtitle: string;
  filter: SeoJobsFeedFilter;
  initialJobs: Job[];
  initialTotal: number;
  initialPage: number;
  initialPages: number;
  browseHref: string;
};

export function SeoJobsFeedClient({
  title,
  subtitle,
  filter,
  initialJobs,
  initialTotal,
  initialPage,
  initialPages,
  browseHref,
}: Props) {
  const [jobsList, setJobsList] = useState(initialJobs);
  const [total, setTotal] = useState(initialTotal);
  const [page, setPage] = useState(initialPage);
  const [totalPages, setTotalPages] = useState(initialPages);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchPage = useCallback(
    async (nextPage: number) => {
      setLoading(true);
      setError(null);
      try {
        const params =
          filter.type === "location"
            ? { location: filter.value, page: nextPage, sort: "recent" as const }
            : { skills: [filter.value], page: nextPage, sort: "recent" as const };
        const data = await jobsApi.list(params);
        setJobsList(data.jobs);
        setTotal(data.total);
        setPage(data.page);
        setTotalPages(data.pages);
      } catch (err) {
        setError((err as Error).message ?? "Failed to load jobs.");
      } finally {
        setLoading(false);
      }
    },
    [filter],
  );

  return (
    <div className="container mx-auto max-w-5xl py-8 px-4">
      <nav className="text-sm text-muted-foreground mb-4">
        <Link href="/jobs" className="hover:underline">
          Jobs
        </Link>
        <span className="mx-2">/</span>
        <span>{title}</span>
      </nav>

      <header className="mb-8">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{title}</h1>
        <p className="mt-3 text-muted-foreground max-w-2xl">{subtitle}</p>
        <div className="mt-4 flex flex-wrap gap-3 text-sm">
          <Link href={browseHref} className="inline-flex items-center gap-1 underline underline-offset-4">
            Advanced filters <Icon name="arrowRight" size={14} />
          </Link>
          <Link href="/auth" className="inline-flex items-center gap-1 underline underline-offset-4">
            Upload CV for AI matches <Icon name="sparkle" size={14} />
          </Link>
        </div>
      </header>

      <p className="text-sm text-muted-foreground mb-4">
        {total > 0 ? `${total.toLocaleString("en-ZM")} open role${total === 1 ? "" : "s"}` : "No open roles right now"}
      </p>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-200 mb-6">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="space-y-3 mb-8">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-36 bg-muted animate-pulse rounded-xl" />
          ))}
        </div>
      ) : jobsList.length === 0 ? (
        <EmptyState
          title="No listings yet"
          description="Check back soon or browse the full jobs feed."
          ctaText="Browse all jobs"
          ctaHref="/jobs"
        />
      ) : (
        <div className="space-y-3 mb-8 pb-24 md:pb-0">
          {jobsList.map((job) => (
            <JobCard
              key={job.id}
              id={job.id}
              title={job.title}
              company={job.company}
              companySlug={job.company_slug ?? null}
              location={job.location}
              skills={job.skills ?? job.skills_required ?? []}
              closingDate={job.closing_date}
              postedAt={job.posted_at}
              salaryMin={job.salary_min}
              salaryMax={job.salary_max}
              employmentType={job.employment_type}
              workArrangement={job.work_arrangement}
              payFrequency={job.pay_frequency}
              requiresZaqa={job.requires_zaqa}
            />
          ))}
        </div>
      )}

      {totalPages > 1 ? (
        <Pagination
          page={page}
          totalPages={totalPages}
          onChange={(next) => {
            void fetchPage(next);
            window.scrollTo({ top: 0, behavior: "smooth" });
          }}
        />
      ) : null}
    </div>
  );
}
