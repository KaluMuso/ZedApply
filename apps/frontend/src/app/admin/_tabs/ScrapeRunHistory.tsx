"use client";

import { useCallback, useEffect, useState } from "react";
import { admin, type ScrapeRun } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";

/** "3h ago" / "just now" — enough resolution for ops timestamps. */
export function relativeTime(iso: string | null | undefined): string {
  if (!iso) return "never";
  const ms = Date.now() - new Date(iso).getTime();
  if (Number.isNaN(ms)) return "unknown";
  const minutes = Math.floor(ms / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

const RUN_PILL: Record<ScrapeRun["status"], "success" | "danger" | "warning"> = {
  complete: "success",
  failed: "danger",
  running: "warning",
};

export function ScrapeRunHistory({
  token,
  refreshKey,
}: {
  token: string;
  /** Bump to reload (e.g. after a force scrape settles). */
  refreshKey: number;
}) {
  const [runs, setRuns] = useState<ScrapeRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await admin.scrapeTargets.runs(token, 15);
      setRuns(data.runs);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load run history");
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between space-y-0">
        <CardTitle className="text-base">Recent runs</CardTitle>
        <Button variant="ghost" size="sm" onClick={() => void load()}>
          Refresh
        </Button>
      </CardHeader>
      <CardContent>
        {error ? (
          <p className="text-sm text-destructive">{error}</p>
        ) : runs === null ? (
          <div className="space-y-2">
            {Array.from({ length: 3 }, (_, i) => (
              <Skeleton key={i} className="h-9 w-full" />
            ))}
          </div>
        ) : runs.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No force-scrape runs yet — use “Force Scrape” on a target to start
            one.
          </p>
        ) : (
          <ul className="divide-y">
            {runs.map((run) => (
              <li
                key={run.run_id}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm"
              >
                <Pill variant={RUN_PILL[run.status]}>{run.status}</Pill>
                <span className="font-medium">
                  {run.company_name ?? "(deleted target)"}
                </span>
                <span className="text-muted-foreground capitalize">
                  {run.target_type}
                </span>
                {run.status === "failed" ? (
                  <span
                    className="max-w-[280px] truncate text-danger-500"
                    title={run.error ?? undefined}
                  >
                    {run.error ?? "unknown error"}
                  </span>
                ) : (
                  <span className="text-muted-foreground">
                    found {run.items_found} · inserted {run.new_inserted}
                  </span>
                )}
                <span className="ml-auto text-xs text-muted-foreground">
                  {relativeTime(run.started_at)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
