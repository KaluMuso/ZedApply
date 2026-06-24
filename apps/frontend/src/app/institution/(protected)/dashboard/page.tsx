"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { institution, type CohortAnalytics, type InstitutionMe } from "@/lib/api";

function pct(n: number, total: number): string {
  if (total <= 0) return "—";
  return `${Math.round((n / total) * 100)}%`;
}

export default function InstitutionDashboardPage() {
  const { token } = useAuth();
  const [me, setMe] = useState<InstitutionMe | null>(null);
  const [analytics, setAnalytics] = useState<Record<string, CohortAnalytics>>({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    setLoading(true);
    void institution
      .me(token)
      .then(async (data) => {
        if (cancelled) return;
        setMe(data);
        const results = await Promise.all(
          data.cohorts.map(async (c) => {
            try {
              const a = await institution.cohortAnalytics(token, c.id);
              return [c.id, a] as const;
            } catch {
              return null;
            }
          }),
        );
        if (cancelled) return;
        const map: Record<string, CohortAnalytics> = {};
        for (const row of results) {
          if (row) map[row[0]] = row[1];
        }
        setAnalytics(map);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-5 w-48 rounded bg-muted" />
        <div className="h-24 rounded-lg border bg-muted/40" />
      </div>
    );
  }

  if (!me) {
    return <p className="text-sm text-muted-foreground">Could not load institution.</p>;
  }

  return (
    <div className="space-y-6">
      <p className="text-sm">
        <strong>{me.institution.name}</strong>
        <span className="text-muted-foreground"> · {me.my_role}</span>
        {me.institution.province ? (
          <span className="text-muted-foreground"> · {me.institution.province}</span>
        ) : null}
      </p>

      <div className="rounded-lg border p-4">
        <h2 className="text-sm font-semibold mb-3">Cohorts</h2>
        {me.cohorts.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No cohorts yet. Ask ZedApply admin to create one and import students.
          </p>
        ) : (
          <ul className="space-y-3">
            {me.cohorts.map((c) => {
              const a = analytics[c.id];
              return (
                <li key={c.id} className="rounded-md border p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-medium">{c.name}</span>
                      {c.label ? (
                        <span className="text-muted-foreground"> ({c.label})</span>
                      ) : null}
                      <span className="text-muted-foreground"> · {c.status}</span>
                    </div>
                    <Link
                      href={`/institution/cohorts/${c.id}`}
                      className="text-primary underline-offset-2 hover:underline"
                    >
                      Details
                    </Link>
                  </div>
                  {a ? (
                    <div className="mt-2 grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs text-muted-foreground">
                      <span>Students: {a.total_students}</span>
                      <span>CV uploaded: {pct(a.cv_uploaded, a.total_students)}</span>
                      <span>Applied: {pct(a.applied, a.total_students)}</span>
                      <span>Placed: {pct(a.placed, a.total_students)}</span>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
