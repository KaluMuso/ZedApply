"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import {
  institutionsApi,
  type InstitutionCohort,
  type InstitutionDashboardStats,
} from "@/lib/api";
import { GraduationCap, Upload, Users, Zap } from "lucide-react";

export default function InstitutionDashboardPage() {
  const { token } = useAuth();
  const [stats, setStats] = useState<InstitutionDashboardStats | null>(null);
  const [cohorts, setCohorts] = useState<InstitutionCohort[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [importing, setImporting] = useState<string | null>(null);
  const [onboarding, setOnboarding] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [selectedCohort, setSelectedCohort] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const [dash, cohortList] = await Promise.all([
        institutionsApi.dashboard(token),
        institutionsApi.cohorts(token),
      ]);
      setStats(dash);
      setCohorts(cohortList);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load institution dashboard");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleImport = async (cohortId: string, file: File) => {
    if (!token) return;
    setImporting(cohortId);
    try {
      await institutionsApi.importCohortCsv(token, cohortId, file);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Import failed");
    } finally {
      setImporting(null);
    }
  };

  const handleOnboard = async (cohortId: string) => {
    if (!token) return;
    setOnboarding(cohortId);
    try {
      await institutionsApi.onboardCohort(token, cohortId);
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Onboarding failed");
    } finally {
      setOnboarding(null);
    }
  };

  if (!token) {
    return (
      <div className="max-w-3xl mx-auto p-6">
        <p className="text-muted-foreground">Sign in as an institution admin to view this dashboard.</p>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="max-w-4xl mx-auto p-6 space-y-4 animate-pulse">
        <div className="h-8 w-64 rounded bg-muted" />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-20 rounded-lg border bg-muted/30" />
          ))}
        </div>
      </div>
    );
  }

  if (error && !stats) {
    return (
      <div className="max-w-3xl mx-auto p-6">
        <p className="text-destructive">{error}</p>
        <p className="text-sm text-muted-foreground mt-2">
          Your account may not be linked to a training institution yet. Contact
          ZedApply to be assigned as an institution admin.
        </p>
        <div className="flex gap-4 text-sm mt-3">
          <Link href="/contact" className="text-primary underline-offset-2 hover:underline">
            Contact ZedApply
          </Link>
          <Link href="/matches" className="text-primary underline-offset-2 hover:underline">
            Back to my matches
          </Link>
        </div>
      </div>
    );
  }

  const statCards = [
    { label: "Total students", value: stats?.total_students ?? 0, icon: Users },
    { label: "Placement rate", value: `${stats?.placement_rate_pct ?? 0}%`, icon: GraduationCap },
    { label: "Matched", value: stats?.matched_count ?? 0, icon: Zap },
    { label: "Pending", value: stats?.pending_count ?? 0, icon: Users },
  ];

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-8">
      <header>
        <h1 className="text-2xl font-semibold">{stats?.institution_name ?? "Institution"}</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Government Skills &amp; Apprenticeship Pipeline — cohort placement analytics
        </p>
      </header>

      {error ? <p className="text-sm text-destructive">{error}</p> : null}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {statCards.map(({ label, value, icon: Icon }) => (
          <div key={label} className="rounded-lg border p-4">
            <Icon className="h-4 w-4 text-muted-foreground mb-2" />
            <p className="text-2xl font-semibold tabular-nums">{value}</p>
            <p className="text-xs text-muted-foreground mt-1">{label}</p>
          </div>
        ))}
      </div>

      {stats?.top_trades && stats.top_trades.length > 0 ? (
        <section className="rounded-lg border p-4">
          <h2 className="font-medium mb-3">Top trades in cohorts</h2>
          <ul className="space-y-1 text-sm">
            {stats.top_trades.map((t) => (
              <li key={t.name} className="flex justify-between">
                <span>{t.name}</span>
                <span className="text-muted-foreground tabular-nums">{t.count}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className="space-y-4">
        <h2 className="font-medium">Cohorts</h2>
        {cohorts.length === 0 ? (
          <p className="text-sm text-muted-foreground">No cohorts yet. Create one via the API or contact support.</p>
        ) : (
          cohorts.map((c) => (
            <div key={c.id} className="rounded-lg border p-4 flex flex-col sm:flex-row sm:items-center gap-3 justify-between">
              <div>
                <p className="font-medium">{c.name}</p>
                <p className="text-xs text-muted-foreground">
                  {c.member_count} students · {c.status}
                  {c.program_name ? ` · ${c.program_name}` : ""}
                </p>
              </div>
              <div className="flex gap-2 flex-wrap">
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-sm border rounded-md px-3 py-1.5 hover:bg-muted/50"
                  disabled={importing === c.id}
                  onClick={() => {
                    setSelectedCohort(c.id);
                    fileRef.current?.click();
                  }}
                >
                  <Upload className="h-3.5 w-3.5" />
                  {importing === c.id ? "Importing…" : "Upload CSV"}
                </button>
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-sm bg-primary text-primary-foreground rounded-md px-3 py-1.5 disabled:opacity-50"
                  disabled={onboarding === c.id || c.member_count === 0}
                  onClick={() => void handleOnboard(c.id)}
                >
                  <Zap className="h-3.5 w-3.5" />
                  {onboarding === c.id ? "Running…" : "Run onboarding"}
                </button>
              </div>
            </div>
          ))
        )}
      </section>

      <input
        ref={fileRef}
        type="file"
        accept=".csv,text/csv"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file && selectedCohort) void handleImport(selectedCohort, file);
          e.target.value = "";
        }}
      />

      <section className="rounded-lg border border-dashed p-4 text-sm text-muted-foreground">
        <p className="font-medium text-foreground mb-1">CSV format</p>
        <code className="text-xs block bg-muted/50 p-2 rounded">
          full_name,phone,email,program,trade,year_of_study,skills
        </code>
        <p className="mt-2">Phone must be +260XXXXXXXXX. Skills comma-separated. Supports 50–1000+ rows per upload.</p>
      </section>
    </div>
  );
}
