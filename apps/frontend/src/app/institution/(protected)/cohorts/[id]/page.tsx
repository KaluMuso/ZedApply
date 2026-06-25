"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { institution, type CohortAnalytics } from "@/lib/api";

export default function InstitutionCohortPage() {
  const params = useParams();
  const cohortId = typeof params?.id === "string" ? params.id : "";
  const { token } = useAuth();
  const [analytics, setAnalytics] = useState<CohortAnalytics | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!token || !cohortId) return;
    let cancelled = false;
    setLoading(true);
    void institution
      .cohortAnalytics(token, cohortId)
      .then((a) => {
        if (!cancelled) setAnalytics(a);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token, cohortId]);

  if (loading) {
    return <div className="h-24 rounded-lg border bg-muted/30 animate-pulse" />;
  }

  if (!analytics) {
    return <p className="text-sm text-muted-foreground">Cohort not found.</p>;
  }

  const stats = [
    { label: "Total students", value: analytics.total_students },
    { label: "Active", value: analytics.active_students },
    { label: "CV uploaded", value: analytics.cv_uploaded },
    { label: "First match", value: analytics.first_match },
    { label: "Applied", value: analytics.applied },
    { label: "Placed", value: analytics.placed },
    { label: "Apprenticeships", value: analytics.apprenticeship_placed },
    { label: "Internships", value: analytics.internship_placed },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold">{analytics.cohort_name}</h2>
        <p className="text-sm text-muted-foreground">
          Placement rate:{" "}
          {analytics.placement_rate != null
            ? `${Math.round(analytics.placement_rate * 100)}%`
            : "—"}
        </p>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {stats.map((s) => (
          <div key={s.label} className="rounded-lg border p-3">
            <div className="text-xs text-muted-foreground">{s.label}</div>
            <div className="text-xl font-semibold mt-1">{s.value}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
