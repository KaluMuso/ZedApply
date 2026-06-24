"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { employer, type EmployerJobRow } from "@/lib/api";

function statusLabel(job: EmployerJobRow): { text: string; className: string } {
  if (job.listing_paid_at && job.is_active) {
    return { text: "Live", className: "text-green-700 bg-green-50" };
  }
  if (job.listing_paid_at) {
    return { text: "Published", className: "text-green-700 bg-green-50" };
  }
  return { text: "Draft — pay K500 to publish", className: "text-amber-800 bg-amber-50" };
}

export default function EmployerJobsPage() {
  const { token } = useAuth();
  const [jobs, setJobs] = useState<EmployerJobRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    if (!token) return;
    setLoading(true);
    void employer
      .listJobs(token)
      .then((res) => setJobs(res.jobs))
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load jobs");
      })
      .finally(() => setLoading(false));
  }, [token]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">Job listings</h1>
          <p className="text-sm text-muted-foreground mt-1">
            Post a role for K500 — we match it to candidates on ZedApply.
          </p>
        </div>
        <Link
          href="/employer/jobs/new"
          className="rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium"
        >
          Post a job
        </Link>
      </div>

      {error ? <p className="text-sm text-destructive">{error}</p> : null}

      {loading ? (
        <div className="space-y-3 animate-pulse">
          <div className="h-16 rounded-lg border bg-muted/40" />
          <div className="h-16 rounded-lg border bg-muted/40" />
        </div>
      ) : jobs.length === 0 ? (
        <div className="rounded-lg border p-6 text-center space-y-3">
          <p className="text-sm text-muted-foreground">No listings yet.</p>
          <Link href="/employer/jobs/new" className="text-sm text-primary underline">
            Create your first job post
          </Link>
        </div>
      ) : (
        <ul className="space-y-3">
          {jobs.map((job) => {
            const status = statusLabel(job);
            return (
              <li key={job.id} className="rounded-lg border p-4 flex flex-wrap gap-3 justify-between">
                <div>
                  <p className="font-medium">{job.title}</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    {[job.location, job.company].filter(Boolean).join(" · ") || "—"}
                  </p>
                  <span
                    className={`inline-block mt-2 text-xs px-2 py-0.5 rounded-full ${status.className}`}
                  >
                    {status.text}
                  </span>
                </div>
                {!job.listing_paid_at ? (
                  <Link
                    href={`/employer/jobs/new?pay=${job.id}`}
                    className="self-center rounded-lg border px-3 py-1.5 text-sm font-medium hover:bg-muted/30"
                  >
                    Pay K500 to publish
                  </Link>
                ) : (
                  <Link
                    href={`/employer/jobs/${job.id}/shortlist`}
                    className="self-center rounded-lg border px-3 py-1.5 text-sm font-medium hover:bg-muted/30"
                  >
                    View matched candidates
                  </Link>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
