"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter, usePathname } from "next/navigation";
import { JobCard } from "@/components/JobCard";
import { EmptyState } from "@/components/shared/EmptyState";
import { ApiError } from "@/lib/api";
import {
  internships as internshipsApi,
  type InternshipListItem,
} from "@/lib/internships-api";

const PAGE_SIZE = 20;

const LOCATION_OPTIONS = [
  "All locations",
  "Lusaka",
  "Kitwe",
  "Ndola",
  "Livingstone",
  "Remote",
];

export default function InternshipsPageClient() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [q, setQ] = useState(searchParams.get("q") ?? "");
  const [location, setLocation] = useState(searchParams.get("location") ?? "");
  const [offset, setOffset] = useState(Number(searchParams.get("offset") ?? "0"));

  const [items, setItems] = useState<InternshipListItem[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const syncUrl = useCallback(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (location) params.set("location", location);
    if (offset > 0) params.set("offset", String(offset));
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [pathname, router, q, location, offset]);

  const fetchPage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await internshipsApi.list({
        q: q || undefined,
        location: location || undefined,
        offset,
        limit: PAGE_SIZE,
      });
      setItems(data.items);
      setTotal(data.total);
      setNextOffset(data.next_offset);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : (err as Error).message ?? "Failed to load internships.";
      setError(msg);
      setItems([]);
      setNextOffset(null);
    } finally {
      setLoading(false);
    }
  }, [q, location, offset]);

  useEffect(() => {
    syncUrl();
  }, [syncUrl]);

  useEffect(() => {
    void fetchPage();
  }, [fetchPage]);

  return (
    <div className="container mx-auto max-w-5xl py-8 px-4">
      <header className="mb-8">
        <p className="text-[11px] font-medium uppercase tracking-[0.2em] text-muted-foreground mb-2">
          Student & early career
        </p>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">Internships in Zambia</h1>
        <p className="mt-3 text-muted-foreground max-w-2xl">
          Paid and unpaid internship postings from employers across Zambia. Upload your CV on
          Zed Apply and get AI-matched roles delivered on WhatsApp.
        </p>
        <Link
          href="/auth?utm_source=internships"
          className="mt-4 inline-block text-sm font-medium underline underline-offset-4"
        >
          Sign up free for internship matches ΓåÆ
        </Link>
      </header>

      <div className="rounded-2xl border bg-card p-4 sm:p-5 mb-6 grid gap-4 sm:grid-cols-[1fr_auto_auto]">
        <label className="block text-sm">
          <span className="text-muted-foreground text-xs uppercase tracking-wide">Search</span>
          <input
            className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
            placeholder="Title or company"
            value={q}
            onChange={(e) => {
              setOffset(0);
              setQ(e.target.value);
            }}
          />
        </label>
        <label className="block text-sm">
          <span className="text-muted-foreground text-xs uppercase tracking-wide">Location</span>
          <select
            className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
            value={location || "All locations"}
            onChange={(e) => {
              setOffset(0);
              setLocation(e.target.value === "All locations" ? "" : e.target.value);
            }}
          >
            {LOCATION_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-end">
          <button
            type="button"
            className="rounded-md border px-4 py-2 text-sm font-medium hover:bg-muted"
            onClick={() => {
              setQ("");
              setLocation("");
              setOffset(0);
            }}
          >
            Clear
          </button>
        </div>
      </div>

      {total != null ? (
        <p className="text-sm text-muted-foreground mb-4">
          {total.toLocaleString("en-ZM")} internship{total === 1 ? "" : "s"}
        </p>
      ) : null}

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-200 mb-6">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="h-36 bg-muted animate-pulse rounded-xl" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          title="No internships right now"
          description="Try another location or check back when employers post new student roles."
          ctaText="Browse all jobs"
          ctaHref="/jobs?employment_type=internship"
        />
      ) : (
        <div className="space-y-3">
          {items.map((job) => (
            <JobCard
              key={job.id}
              id={job.id}
              title={job.title}
              company={job.company}
              location={job.location}
              skills={[]}
              closingDate={job.closing_date}
              postedAt={job.created_at}
              salaryMin={job.salary_min}
              salaryMax={job.salary_max}
              employmentType={job.employment_type ?? "internship"}
              workArrangement={job.work_arrangement}
            />
          ))}
        </div>
      )}

      <div className="mt-8 flex items-center justify-between gap-4">
        <button
          type="button"
          className="rounded-md border px-4 py-2 text-sm disabled:opacity-40"
          disabled={offset === 0 || loading}
          onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
        >
          Previous
        </button>
        <button
          type="button"
          className="rounded-md border px-4 py-2 text-sm disabled:opacity-40"
          disabled={nextOffset == null || loading}
          onClick={() => nextOffset != null && setOffset(nextOffset)}
        >
          Next
        </button>
      </div>
    </div>
  );
}