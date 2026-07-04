"use client";

import { useCallback, useEffect, useState } from "react";
import { admin, type AdminJobReviewRow } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { notify } from "@/lib/toast";
import { ReviewQueueOverviewStrip } from "../_components/ReviewQueueOverviewStrip";

type Draft = {
  title: string;
  company: string;
  description: string;
  apply_url: string;
  apply_email: string;
  closing_date: string;
  location: string;
  source_url: string;
  employment_type: string;
  salary_text: string;
};

type QueuePreset = "all" | "active_no_deadline";

const PRESET_LABELS: Record<QueuePreset, string> = {
  all: "All pending review",
  active_no_deadline: "Active · no deadline · has apply path",
};

const REASON_LABELS: Record<string, string> = {
  thin_content: "Thin description",
  insufficient_skills: "< 3 skills",
};

function reasonLabel(token: string): string {
  return REASON_LABELS[token] ?? token;
}

function emptyDraft(): Draft {
  return { title: "", company: "", description: "", apply_url: "", apply_email: "", closing_date: "", location: "", source_url: "", employment_type: "", salary_text: "" };
}

export function ReviewJobsTab({ token }: { token: string }) {
  const [jobs, setJobs] = useState<AdminJobReviewRow[]>([]);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [preset, setPreset] = useState<QueuePreset>("all");
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [savingIds, setSavingIds] = useState<Set<string>>(new Set());
  const [bulkClearing, setBulkClearing] = useState(false);
  const [bulkActioning, setBulkActioning] = useState(false);
  const [scrapeUrl, setScrapeUrl] = useState("");
  const [scrapeCompany, setScrapeCompany] = useState("");
  const [scrapeLocation, setScrapeLocation] = useState("");
  const [scraping, setScraping] = useState(false);
  
  const [dismissModalOpen, setDismissModalOpen] = useState(false);
  const [dismissJobId, setDismissJobId] = useState("");
  const [dismissReason, setDismissReason] = useState("");
  const [dismissReasonCode, setDismissReasonCode] = useState<string>("other");

  const loadQueue = useCallback(async () => {
    setLoading(true);
    try {
      const res = await admin.track4eReviewQueue(token, {
        page,
        per_page: 25,
        preset: preset === "all" ? undefined : preset,
      });
      setJobs(res.jobs);
      setPages(res.pages);
      setTotal(res.total);
      setDrafts((current) => {
        const next = { ...current };
        for (const job of res.jobs) {
          if (!next[job.id]) {
            next[job.id] = {
              title: job.title || "",
              company: job.company || "",
              description: job.description || "",
              apply_url: "",
              apply_email: "",
              closing_date: "",
              location: job.location || "",
              source_url: job.source_url || "",
              employment_type: "",
              salary_text: "",
            };
          }
        }
        return next;
      });
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Failed to load review queue");
    } finally {
      setLoading(false);
    }
  }, [page, preset, token]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    setPage(1);
    setSelected(new Set());
  }, [preset]);

  const updateDraft = (jobId: string, field: keyof Draft, value: string) => {
    setDrafts((current) => ({
      ...current,
      [jobId]: { ...(current[jobId] ?? emptyDraft()), [field]: value },
    }));
  };

  const saveJob = async (jobId: string) => {
    const draft = drafts[jobId] ?? emptyDraft();
    const payload = Object.fromEntries(
      Object.entries(draft).filter(([k, v]) => typeof v === "string" && v.trim() !== "" && !k.startsWith("dismiss_"))
    );
    setSavingIds((prev) => new Set(prev).add(jobId));
    try {
      await admin.updateTrack4eReviewJob(token, jobId, payload);
      notify.custom.success("Job updated.");
      setSelected((prev) => {
        const next = new Set(prev);
        next.delete(jobId);
        return next;
      });
      await loadQueue();
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Could not save job");
    } finally {
      setSavingIds((prev) => {
        const n = new Set(prev);
        n.delete(jobId);
        return n;
      });
    }
  };

  const openDismissModal = (jobId: string) => {
    setDismissJobId(jobId);
    setDismissReason("");
    setDismissReasonCode("other");
    setDismissModalOpen(true);
  };

  const confirmDismiss = async () => {
    if (!dismissJobId || !dismissReason.trim()) {
      notify.error("Please provide a reason.");
      return;
    }
    setSavingIds((prev) => new Set(prev).add(dismissJobId));
    try {
      await admin.dismissTrack4eReviewJob(token, dismissJobId, {
        reason: dismissReason.trim(),
        reason_code: dismissReasonCode,
      });
      notify.custom.success("Job dismissed.");
      setSelected((prev) => {
        const next = new Set(prev);
        next.delete(dismissJobId);
        return next;
      });
      setDismissModalOpen(false);
      await loadQueue();
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Failed to dismiss job");
    } finally {
      setSavingIds((prev) => {
        const n = new Set(prev);
        n.delete(dismissJobId);
        return n;
      });
    }
  };

  const deepEnrichJob = async (jobId: string) => {
    setSavingIds((prev) => new Set(prev).add(jobId));
    try {
      const res = await admin.forceDeepEnrich(token, jobId);
      if (res.enriched) {
        if (res.outcome === "split") {
          notify.custom.success("Job was split into multiple individual roles.");
        } else {
          notify.custom.success("Job successfully deep-enriched.");
        }
        await loadQueue();
      } else {
        notify.custom.info("Deep enrich ran, but returned no new data.");
      }
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Deep enrich failed");
    } finally {
      setSavingIds((prev) => {
        const n = new Set(prev);
        n.delete(jobId);
        return n;
      });
    }
  };

  const autoDismissHidden = async (dryRun: boolean) => {
    setBulkClearing(true);
    try {
      const res = await admin.bulkAutoDismissHiddenReview(token, { dry_run: dryRun });
      if (dryRun) {
        notify.custom.info(`${res.eligible} hidden job(s) can leave the review queue.`);
      } else {
        notify.custom.success(`Cleared ${res.dismissed} hidden job(s).`);
        await loadQueue();
      }
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Bulk clear failed");
    } finally {
      setBulkClearing(false);
    }
  };

  const bulkAction = async (action: "duplicate" | "inactive") => {
    const ids = [...selected];
    if (!ids.length) {
      notify.error("Select at least one job.");
      return;
    }
    setBulkActioning(true);
    try {
      const res =
        action === "duplicate"
          ? await admin.bulkMarkReviewDuplicate(token, ids)
          : await admin.bulkPermanentlyInactive(token, ids);
      setSelected(new Set());
      const verb = action === "duplicate" ? "marked duplicate" : "set permanently inactive";
      notify.custom.success(`${res.updated} job(s) ${verb}.`);
      await loadQueue();
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Bulk action failed");
    } finally {
      setBulkActioning(false);
    }
  };

  const handleScrapeLink = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scrapeUrl.trim()) return;
    setScraping(true);
    try {
      const res = await admin.ingestUrl(token, {
        url: scrapeUrl.trim(),
        override_company: scrapeCompany.trim() || undefined,
        override_location: scrapeLocation.trim() || undefined,
      });
      if (res.status === "excluded_foreign_country") {
        notify.custom.info(`Excluded by foreign-country filter: ${res.extraction_warnings.join(", ")}`);
      } else {
        notify.custom.success(`Job ingested successfully and sent to review queue.`);
        if (res.extraction_warnings.length > 0) {
          notify.custom.info(res.extraction_warnings.join(", "));
        }
      }
      setScrapeUrl("");
      setScrapeCompany("");
      setScrapeLocation("");
      await loadQueue();
    } catch (e: any) {
      if (e.status === 409) {
        notify.error(`Duplicate job found: ${e.body?.detail || "already exists"}`);
      } else {
        notify.error(e instanceof Error ? e.message : "Scrape failed");
      }
    } finally {
      setScraping(false);
    }
  };

  const toggleSelect = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectAllOnPage = () => {
    const pageIds = jobs.map((j) => j.id);
    const allSelected = pageIds.length > 0 && pageIds.every((id) => selected.has(id));
    setSelected((prev) => {
      const next = new Set(prev);
      if (allSelected) {
        for (const id of pageIds) next.delete(id);
      } else {
        for (const id of pageIds) next.add(id);
      }
      return next;
    });
  };

  const pageIds = jobs.map((j) => j.id);
  const allOnPageSelected =
    pageIds.length > 0 && pageIds.every((id) => selected.has(id));

  return (
    <div className="space-y-4">
      <Card className="bg-muted/50 border-dashed">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Manual Ingest</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleScrapeLink} className="flex flex-col gap-2 max-w-xl">
            <Input
              placeholder="https://company.com/careers/job"
              value={scrapeUrl}
              onChange={(e) => setScrapeUrl(e.target.value)}
              disabled={scraping}
            />
            <div className="flex gap-2">
              <Input
                placeholder="Override Company (Optional)"
                value={scrapeCompany}
                onChange={(e) => setScrapeCompany(e.target.value)}
                disabled={scraping}
              />
              <Input
                placeholder="Override Location (Optional)"
                value={scrapeLocation}
                onChange={(e) => setScrapeLocation(e.target.value)}
                disabled={scraping}
              />
            </div>
            <Button type="submit" disabled={scraping || !scrapeUrl.trim()}>
              {scraping ? "Scraping…" : "Scrape & Ingest"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <ReviewQueueOverviewStrip token={token} onChanged={() => void loadQueue()} />

      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm text-muted-foreground" htmlFor="review-queue-preset">
          Filter
        </label>
        <select
          id="review-queue-preset"
          className="rounded-md border bg-background px-2 py-1.5 text-sm"
          value={preset}
          onChange={(e) => setPreset(e.target.value as QueuePreset)}
        >
          {(Object.keys(PRESET_LABELS) as QueuePreset[]).map((key) => (
            <option key={key} value={key}>
              {PRESET_LABELS[key]}
            </option>
          ))}
        </select>
        {!loading && (
          <span className="text-xs text-muted-foreground">
            {total.toLocaleString()} matching
            {selected.size > 0 ? ` · ${selected.size} selected` : ""}
          </span>
        )}
      </div>

      {preset === "active_no_deadline" && (
        <p className="text-xs text-amber-900 dark:text-amber-100 rounded-md border border-amber-200 bg-amber-50 dark:border-amber-900 dark:bg-amber-950/50 px-3 py-2 max-w-3xl">
          These jobs are live on /jobs but blocked from matches until you add a closing date or
          confirm a duplicate. Do not use safe bulk dismiss — judge each row. See{" "}
          <code className="text-[11px]">docs/admin_job_review_cleanup.md</code>.
        </p>
      )}

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={bulkClearing || bulkActioning}
          onClick={() => void autoDismissHidden(true)}
        >
          Preview hidden clear
        </Button>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={bulkClearing || bulkActioning}
          onClick={() => void autoDismissHidden(false)}
        >
          Clear hidden backlog
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void bulkAction("duplicate")}
          disabled={!selected.size || bulkActioning || bulkClearing}
        >
          {bulkActioning ? "Working…" : `Mark selected duplicate (${selected.size})`}
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void bulkAction("inactive")}
          disabled={!selected.size || bulkActioning || bulkClearing}
        >
          Permanently inactive ({selected.size})
        </Button>
      </div>

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading review queue…</p>
      ) : jobs.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          No jobs pending review{preset !== "all" ? " for this filter" : ""}.
        </p>
      ) : (
        <>
          <div className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              id="review-select-all-page"
              checked={allOnPageSelected}
              onChange={toggleSelectAllOnPage}
              aria-label="Select all jobs on this page"
            />
            <label htmlFor="review-select-all-page" className="text-muted-foreground">
              Select all on this page
            </label>
          </div>
          {jobs.map((job) => {
            const draft = drafts[job.id] ?? emptyDraft();
            return (
              <Card key={job.id}>
                <CardHeader className="pb-2">
                  <div className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      checked={selected.has(job.id)}
                      onChange={() => toggleSelect(job.id)}
                      aria-label={`Select ${job.title}`}
                    />
                    <div className="flex-1 min-w-0">
                      <CardTitle className="text-base">{job.title}</CardTitle>
                      <p className="text-sm text-muted-foreground">
                        {job.company || "—"} · {job.source}
                        {job.is_active ? " · active" : " · inactive"}
                        {job.reasons.length > 0 && (
                          <> · Flags: {job.reasons.map(reasonLabel).join(", ")}</>
                        )}
                      </p>
                      {job.source_url && (
                        <a
                          href={job.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-xs underline"
                          style={{ color: "var(--copper-600)" }}
                        >
                          View original posting →
                        </a>
                      )}
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="grid gap-3 sm:grid-cols-3">
                  <div className="sm:col-span-3">
                    <label className="text-xs text-muted-foreground">Title</label>
                    <Input
                      value={draft.title}
                      onChange={(e) => updateDraft(job.id, "title", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <label className="text-xs text-muted-foreground">Company</label>
                    <Input
                      value={draft.company}
                      onChange={(e) => updateDraft(job.id, "company", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <label className="text-xs text-muted-foreground">Description</label>
                    <textarea
                      className="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                      rows={6}
                      value={draft.description}
                      onChange={(e) => updateDraft(job.id, "description", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <label className="text-xs text-muted-foreground">Apply URL</label>
                    <Input
                      placeholder="https://..."
                      value={draft.apply_url}
                      onChange={(e) => updateDraft(job.id, "apply_url", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <label className="text-xs text-muted-foreground">Apply Email</label>
                    <Input
                      placeholder="jobs@..."
                      value={draft.apply_email}
                      onChange={(e) => updateDraft(job.id, "apply_email", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <label className="text-xs text-muted-foreground">Location</label>
                    <Input
                      placeholder="e.g. Lusaka, Zambia"
                      value={draft.location}
                      onChange={(e) => updateDraft(job.id, "location", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <label className="text-xs text-muted-foreground">Source URL</label>
                    <Input
                      placeholder="https://..."
                      value={draft.source_url}
                      onChange={(e) => updateDraft(job.id, "source_url", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <label className="text-xs text-muted-foreground">Employment Type</label>
                    <Input
                      placeholder="Full-time, Contract, etc."
                      value={draft.employment_type}
                      onChange={(e) => updateDraft(job.id, "employment_type", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <label className="text-xs text-muted-foreground">Salary Text</label>
                    <Input
                      placeholder="e.g. ZMW 10k - 15k"
                      value={draft.salary_text}
                      onChange={(e) => updateDraft(job.id, "salary_text", e.target.value)}
                    />
                  </div>
                  <div className="sm:col-span-1">
                    <label className="text-xs text-muted-foreground">Closing Date</label>
                    <Input
                      type="date"
                      value={draft.closing_date}
                      onChange={(e) => updateDraft(job.id, "closing_date", e.target.value)}
                    />
                  </div>
                  <div className="flex flex-wrap items-center justify-end gap-2 px-4 py-3 bg-muted/30 border-t border-border mt-2">
                    <Button
                      type="button"
                      size="sm"
                      className="w-fit"
                      disabled={savingIds.has(job.id)}
                      onClick={() => saveJob(job.id)}
                    >
                      {savingIds.has(job.id) ? "Saving…" : "Save & publish"}
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="destructive"
                      className="w-fit"
                      disabled={savingIds.has(job.id)}
                      onClick={() => openDismissModal(job.id)}
                    >
                      Dismiss ▾
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="w-fit"
                      disabled={savingIds.has(job.id)}
                      onClick={() => deepEnrichJob(job.id)}
                    >
                      {savingIds.has(job.id) ? "Enriching…" : "Deep Enrich / Split"}
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </>
      )}

      {pages > 1 && (
        <div className="flex gap-2 justify-center">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            Previous
          </Button>
          <span className="text-sm self-center">
            Page {page} of {pages}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page >= pages}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </Button>
        </div>
      )}

      {dismissModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="bg-background rounded-lg shadow-lg w-full max-w-md p-6 flex flex-col gap-4">
            <h2 className="text-lg font-bold">Dismiss Job</h2>
            <div className="space-y-2">
              <label className="text-sm font-medium">Reason Code</label>
              <div className="grid grid-cols-2 gap-2 text-sm">
                {[
                  { value: "foreign_country", label: "Foreign Country" },
                  { value: "duplicate", label: "Duplicate" },
                  { value: "spam", label: "Spam / Junk" },
                  { value: "closed", label: "Closed / Expired" },
                  { value: "low_quality", label: "Low Quality" },
                  { value: "other", label: "Other" },
                ].map((opt) => (
                  <label key={opt.value} className="flex items-center gap-2">
                    <input
                      type="radio"
                      name="dismissReasonCode"
                      value={opt.value}
                      checked={dismissReasonCode === opt.value}
                      onChange={(e) => setDismissReasonCode(e.target.value)}
                    />
                    {opt.label}
                  </label>
                ))}
              </div>
            </div>
            <div className="space-y-2">
              <label className="text-sm font-medium">Detailed Reason</label>
              <textarea
                className="w-full min-h-[100px] border rounded-md p-2 text-sm bg-transparent"
                placeholder="Why are you dismissing this job?"
                value={dismissReason}
                onChange={(e) => setDismissReason(e.target.value)}
              />
            </div>
            <div className="flex justify-end gap-2 mt-2">
              <Button variant="outline" onClick={() => setDismissModalOpen(false)}>
                Cancel
              </Button>
              <Button variant="destructive" onClick={confirmDismiss} disabled={!dismissReason.trim()}>
                Confirm Dismiss
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
