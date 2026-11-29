"use client";

import { useEffect, useState, useCallback } from "react";
import { admin, type ScrapeTarget } from "@/lib/api";
import { notify } from "@/lib/toast";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/ui/pill";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ScrapeRunHistory, relativeTime } from "./ScrapeRunHistory";

/** Due when last_scraped_at + cron_interval_hours is in the past. */
function isOverdue(t: ScrapeTarget): boolean {
  if (!t.is_active) return false;
  if (!t.last_scraped_at) return true;
  const due =
    new Date(t.last_scraped_at).getTime() + t.cron_interval_hours * 3_600_000;
  return due < Date.now();
}

export function ScrapeTargetsTab({ token }: { token: string }) {
  const [targets, setTargets] = useState<ScrapeTarget[]>([]);
  const [loading, setLoading] = useState(true);
  const [companyName, setCompanyName] = useState("");
  const [url, setUrl] = useState("");
  const [interval, setIntervalHours] = useState(72);
  const [targetType, setTargetType] = useState("jobs");
  const [adding, setAdding] = useState(false);
  const [triggering, setTriggering] = useState(false);
  const [forcingId, setForcingId] = useState<string | null>(null);
  const [deleteCandidate, setDeleteCandidate] = useState<ScrapeTarget | null>(null);
  const [runsRefreshKey, setRunsRefreshKey] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await admin.scrapeTargets.list(token);
      setTargets(data || []);
    } catch (error) {
      notify.error((error instanceof Error && error.message) || "Failed to load targets");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  const onAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!companyName.trim() || !url.trim()) return;
    setAdding(true);
    try {
      await admin.scrapeTargets.add({
        company_name: companyName.trim(),
        url: url.trim(),
        cron_interval_hours: interval,
        target_type: targetType,
      }, token);
      notify.success("Target added");
      setCompanyName("");
      setUrl("");
      setIntervalHours(72);
      setTargetType("jobs");
      load();
    } catch (error) {
      notify.error((error instanceof Error && error.message) || "Failed to add target");
    } finally {
      setAdding(false);
    }
  };

  const onToggle = async (id: string, currentStatus: boolean) => {
    try {
      await admin.scrapeTargets.toggle(id, !currentStatus, token);
      load();
    } catch (error) {
      notify.error((error instanceof Error && error.message) || "Failed to toggle status");
    }
  };

  const onConfirmDelete = async () => {
    if (!deleteCandidate) return;
    try {
      await admin.scrapeTargets.delete(deleteCandidate.id, token);
      notify.success("Target deleted");
      load();
    } catch (error) {
      notify.error((error instanceof Error && error.message) || "Failed to delete target");
    } finally {
      setDeleteCandidate(null);
    }
  };

  const onTriggerAll = async () => {
    setTriggering(true);
    try {
      const res = await admin.scrapeTargets.trigger(token);
      notify.success(`Processed ${res.processed} targets`);
      load();
      setRunsRefreshKey((k) => k + 1);
    } catch (e) {
      notify.error((e instanceof Error && e.message) || "Failed to trigger");
    } finally {
      setTriggering(false);
    }
  };

  const onForceTarget = async (id: string) => {
    setForcingId(id);
    try {
      const start = await admin.scrapeTargets.force(id, token);
      notify.success(`Scrape started for ${start.company_name}…`);
      // Poll the background run until it settles (scrapes can take ~1 min).
      const POLL_MS = 5_000;
      const MAX_POLLS = 36; // 3 minutes
      for (let i = 0; i < MAX_POLLS; i++) {
        await new Promise((resolve) => setTimeout(resolve, POLL_MS));
        const run = await admin.scrapeTargets.forceStatus(start.run_id, token);
        if (run.status === "complete") {
          notify.success(
            `Found ${run.items_found} items, inserted ${run.new_inserted}`
          );
          load();
          setRunsRefreshKey((k) => k + 1);
          return;
        }
        if (run.status === "failed") {
          notify.error(`Scrape failed: ${run.error || "unknown error"}`);
          load();
          setRunsRefreshKey((k) => k + 1);
          return;
        }
      }
      notify.error("Scrape is still running — check back shortly");
      load();
      setRunsRefreshKey((k) => k + 1);
    } catch (e) {
      notify.error((e instanceof Error && e.message) || "Failed to force scrape");
    } finally {
      setForcingId(null);
    }
  };

  return (
    <div className="space-y-8">
      <div className="flex justify-between items-center">
        <h2 className="text-xl font-semibold tracking-tight">Scrape Targets</h2>
        <Button onClick={onTriggerAll} disabled={triggering}>
          {triggering ? "Triggering…" : "Trigger Due Targets"}
        </Button>
      </div>

      <div className="rounded-lg border bg-card text-card-foreground shadow-sm">
        <div className="p-6">
          <form onSubmit={onAdd} className="flex flex-col gap-4 md:flex-row md:items-end">
            <div className="flex-1 space-y-1">
              <label className="text-sm font-medium">Company Name</label>
              <Input
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder="e.g. Bank of Zambia"
              />
            </div>
            <div className="flex-1 space-y-1">
              <label className="text-sm font-medium">URL</label>
              <Input
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://..."
              />
            </div>
            <div className="w-32 space-y-1">
              <label className="text-sm font-medium">Type</label>
              <select
                value={targetType}
                onChange={(e) => setTargetType(e.target.value)}
                className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
              >
                <option value="jobs">Jobs</option>
                <option value="tenders">Tenders</option>
              </select>
            </div>
            <div className="w-24 space-y-1">
              <label className="text-sm font-medium">Interval (h)</label>
              <Input
                type="number"
                value={interval}
                onChange={(e) => setIntervalHours(Number(e.target.value))}
                min={1}
              />
            </div>
            <Button type="submit" disabled={adding}>
              Add Target
            </Button>
          </form>
        </div>
      </div>

      <div className="rounded-lg border overflow-x-auto">
        <table className="w-full text-sm min-w-[800px]">
          <thead className="border-b bg-muted/50 text-left">
            <tr>
              <th className="p-3 font-medium">Company</th>
              <th className="p-3 font-medium">Type</th>
              <th className="p-3 font-medium">URL</th>
              <th className="p-3 font-medium">Interval</th>
              <th className="p-3 font-medium">Last Scraped</th>
              <th className="p-3 font-medium" title="Items created by this target in the last 30 days, and how many are live">
                Yield (30d)
              </th>
              <th className="p-3 font-medium text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {loading && targets.length === 0 ? (
              [0, 1, 2].map((i) => (
                <tr key={i}>
                  <td colSpan={7} className="p-3">
                    <Skeleton className="h-8 w-full" />
                  </td>
                </tr>
              ))
            ) : targets.length === 0 ? (
              <tr>
                <td colSpan={7} className="p-4 text-center text-muted-foreground">
                  No targets configured — add a careers or tenders page above.
                </td>
              </tr>
            ) : (
              targets.map((t) => (
                <tr key={t.id} className={!t.is_active ? "opacity-50 bg-muted/20" : ""}>
                  <td className="p-3 font-medium">
                    <span className="flex items-center gap-2">
                      {t.company_name}
                      {!t.is_active ? (
                        <Pill variant="muted">paused</Pill>
                      ) : isOverdue(t) ? (
                        <Pill variant="warning">due</Pill>
                      ) : null}
                      {t.last_status === "ok" && (t.consecutive_empty_runs ?? 0) >= 2 ? (
                        <span title="Last runs succeeded but found no listings">
                          <Pill variant="warning">empty x{t.consecutive_empty_runs}</Pill>
                        </span>
                      ) : null}
                      {t.last_status === "error" ? (
                        <span title={t.last_error ?? undefined}>
                          <Pill variant="danger">
                            failed{t.consecutive_failures ? ` x${t.consecutive_failures}` : ""}
                          </Pill>
                        </span>
                      ) : null}
                    </span>
                  </td>
                  <td className="p-3 capitalize text-muted-foreground">{t.target_type || "jobs"}</td>
                  <td className="p-3 max-w-[200px] sm:max-w-xs truncate" title={t.url}>
                    <a href={t.url} target="_blank" rel="noreferrer" className="text-blue-500 hover:underline">
                      {t.url}
                    </a>
                  </td>
                  <td className="p-3">{t.cron_interval_hours}h</td>
                  <td
                    className="p-3 text-muted-foreground"
                    title={t.last_scraped_at ? new Date(t.last_scraped_at).toLocaleString() : undefined}
                  >
                    {relativeTime(t.last_scraped_at)}
                  </td>
                  <td
                    className="p-3 whitespace-nowrap"
                    title={`Created in the last ${t.yield_window_days ?? 30} days / live (published)`}
                    data-testid={`yield-${t.id}`}
                  >
                    {t.jobs_found_30d ?? 0} found / {t.jobs_published_30d ?? 0} live
                  </td>
                  <td className="p-3 text-right space-x-2 whitespace-nowrap">
                    <button
                      onClick={() => onForceTarget(t.id)}
                      disabled={forcingId === t.id}
                      className="text-xs font-medium text-blue-600 hover:text-blue-800 dark:text-blue-400 dark:hover:text-blue-300 disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {forcingId === t.id ? "Scraping…" : "Force Scrape"}
                    </button>
                    <button
                      onClick={() => onToggle(t.id, t.is_active)}
                      className="text-xs font-medium text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                    >
                      {t.is_active ? "Disable" : "Enable"}
                    </button>
                    <button
                      onClick={() => setDeleteCandidate(t)}
                      className="text-xs font-medium text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-300"
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <ScrapeRunHistory token={token} refreshKey={runsRefreshKey} />

      <Dialog open={deleteCandidate !== null} onOpenChange={(open) => !open && setDeleteCandidate(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete scrape target?</DialogTitle>
            <DialogDescription>
              {deleteCandidate
                ? `"${deleteCandidate.company_name}" will no longer be scraped. Existing jobs/tenders are kept.`
                : ""}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="secondary" onClick={() => setDeleteCandidate(null)}>
              Cancel
            </Button>
            <Button variant="destructive" onClick={() => void onConfirmDelete()}>
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
