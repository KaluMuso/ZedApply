"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/ui/pill";
import { notify } from "@/lib/toast";
import {
  adminIngestApi,
  type AdminIngestUrlResponse,
  type TenderIngestPdfResponse,
  type TenderIngestPipelineStatusResponse,
} from "@/lib/admin-ingest-api";
import { CsvUploadCard } from "@/components/admin/CsvUploadCard";
import { CompanyLogoUploadCard } from "@/components/admin/CompanyLogoUploadCard";
import { PlayCircle, Link as LinkIcon, RefreshCw } from "lucide-react";

/** The start response has no counters yet — normalize into the status shape. */
type PipelineView = Omit<
  TenderIngestPipelineStatusResponse,
  "tenders_inserted" | "tenders_updated" | "errors_count" | "finished_at"
> &
  Partial<
    Pick<
      TenderIngestPipelineStatusResponse,
      "tenders_inserted" | "tenders_updated" | "errors_count" | "finished_at"
    >
  >;

const PIPELINE_PILL: Record<string, "success" | "danger" | "warning"> = {
  complete: "success",
  failed: "danger",
  running: "warning",
};

const MAX_POLL_FAILURES = 3;

export function DataIngestTab({ token }: { token: string }) {
  // Pipeline State
  const [pipelineRunId, setPipelineRunId] = useState<string | null>(null);
  const [pipelineStatus, setPipelineStatus] = useState<PipelineView | null>(null);
  const [pipelineStarting, setPipelineStarting] = useState(false);
  const [pollError, setPollError] = useState<string | null>(null);
  const [showConfirmModal, setShowConfirmModal] = useState(false);

  // Single URL State
  const [jobUrl, setJobUrl] = useState("");
  const [ingestingJob, setIngestingJob] = useState(false);
  const [jobResult, setJobResult] = useState<AdminIngestUrlResponse | null>(null);

  const [tenderPdfUrl, setTenderPdfUrl] = useState("");
  const [tenderPdfEntity, setTenderPdfEntity] = useState("");
  const [ingestingTender, setIngestingTender] = useState(false);
  const [tenderPdfResult, setTenderPdfResult] = useState<TenderIngestPdfResponse | null>(null);

  // Pipeline polling — stops after MAX_POLL_FAILURES consecutive failures
  // instead of console-erroring forever.
  useEffect(() => {
    let interval: ReturnType<typeof setInterval> | undefined;
    let failures = 0;
    if (pipelineRunId && pipelineStatus?.status === "running") {
      interval = setInterval(async () => {
        try {
          const res = await adminIngestApi.getTenderPipelineStatus(token, pipelineRunId);
          failures = 0;
          setPollError(null);
          setPipelineStatus(res);
          if (res.status !== "running") {
            clearInterval(interval);
          }
        } catch (e) {
          failures += 1;
          if (failures >= MAX_POLL_FAILURES) {
            clearInterval(interval);
            setPollError(
              e instanceof Error
                ? `Status polling stopped: ${e.message}`
                : "Status polling stopped — reload the page to resume.",
            );
          }
        }
      }, 10000); // 10s poll
    }
    return () => clearInterval(interval);
  }, [pipelineRunId, pipelineStatus?.status, token]);

  const handleStartPipeline = async () => {
    setPipelineStarting(true);
    try {
      const res = await adminIngestApi.startTenderPipeline(token);
      setPipelineRunId(res.run_id);
      setPipelineStatus({ ...res, status: "running" });
      setPollError(null);
      notify.success("Pipeline started!");
      setShowConfirmModal(false);
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Failed to start pipeline");
    } finally {
      setPipelineStarting(false);
    }
  };

  const handleJobIngest = async () => {
    if (!jobUrl) return;
    setIngestingJob(true);
    setJobResult(null);
    try {
      const res = await adminIngestApi.ingestJobUrl(token, { url: jobUrl, parse_mode: "auto" });
      setJobResult(res);
      notify.success("Job ingested successfully!");
      setJobUrl("");
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Failed to ingest job");
    } finally {
      setIngestingJob(false);
    }
  };

  const handleTenderPdfIngest = async () => {
    if (!tenderPdfUrl) return;
    setIngestingTender(true);
    setTenderPdfResult(null);
    try {
      const res = await adminIngestApi.ingestTenderPdf(token, {
        pdf_url: tenderPdfUrl,
        procuring_entity: tenderPdfEntity || undefined
      });
      setTenderPdfResult(res);
      notify.success("Tender PDF processed!");
      setTenderPdfUrl("");
      setTenderPdfEntity("");
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Failed to ingest tender PDF");
    } finally {
      setIngestingTender(false);
    }
  };

  return (
    <div className="flex flex-col gap-8 max-w-5xl mx-auto w-full pb-12">
      <div className="flex flex-col gap-2">
        <h2 className="text-2xl font-bold tracking-tight">Data Ingest</h2>
        <p className="text-muted-foreground">
          Import data via CSV, trigger background scraping pipelines, or manually ingest single URLs.
        </p>
      </div>

      {/* SECTION A: CSV Bulk Upload */}
      <section className="flex flex-col gap-4">
        <h3 className="text-xl font-semibold border-b border-border pb-2">CSV Bulk Upload</h3>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <CsvUploadCard
            title="Companies CSV"
            endpoint="/admin/companies/import-csv"
            schemaHint="Required headers: name, website, industry"
            onUpload={(file) => adminIngestApi.importCompaniesCsv(token, file)}
          />
          <CompanyLogoUploadCard token={token} />
          <CsvUploadCard
            title="Procurement Sources CSV"
            endpoint="/admin/procurement-sources/import-csv"
            schemaHint="Required headers: name, tender_url"
            onUpload={(file) => adminIngestApi.importProcurementSourcesCsv(token, file)}
          />
          <CsvUploadCard
            title="Tenders CSV"
            endpoint="/admin/tenders/import-csv"
            schemaHint="Required headers: Title, Procuring Entity, Closing Date, Province"
            onUpload={(file) => adminIngestApi.importTendersCsv(token, file)}
          />
        </div>
      </section>

      {/* SECTION B: Tender pipeline */}
      <section className="flex flex-col gap-4">
        <h3 className="text-xl font-semibold border-b border-border pb-2">Tender Pipeline (Live Scrape)</h3>
        <div className="bg-card border border-border rounded-xl p-6 flex flex-col gap-6">
          <div className="flex justify-between items-start flex-col sm:flex-row gap-4">
            <div>
              <h4 className="font-medium text-lg">Batch Scrape All Sources</h4>
              <p className="text-sm text-muted-foreground mt-1 max-w-2xl">
                This kicks off the background pipeline to visit all active procurement sources,
                download new PDFs, and use LLMs to extract structured tender data.
              </p>
            </div>
            {!pipelineStatus || pipelineStatus.status !== "running" ? (
              <Button
                variant="destructive"
                onClick={() => setShowConfirmModal(true)}
              >
                <PlayCircle className="w-4 h-4 mr-2" /> Run pipeline now
              </Button>
            ) : (
              <Button variant="outline" disabled>
                <RefreshCw className="w-4 h-4 mr-2 animate-spin" /> Pipeline running...
              </Button>
            )}
          </div>

          {/* Status Display */}
          {pipelineStatus && (
            <div className="bg-muted rounded-lg p-4 flex flex-col gap-4 border border-border">
              <div className="flex justify-between items-center">
                <span className="font-medium">
                  Run ID: <span className="font-mono text-xs text-muted-foreground">{pipelineStatus.run_id}</span>
                </span>
                <Pill variant={PIPELINE_PILL[pipelineStatus.status] ?? "muted"}>
                  {pipelineStatus.status === "complete" ? "COMPLETE" : pipelineStatus.status.toUpperCase()}
                </Pill>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                <div className="flex flex-col">
                  <span className="text-xs text-muted-foreground uppercase tracking-wider">Sources</span>
                  <span className="text-xl font-bold">{pipelineStatus.sources_queued}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-xs text-muted-foreground uppercase tracking-wider">Inserted</span>
                  <span className="text-xl font-bold text-emerald-600">{pipelineStatus.tenders_inserted ?? 0}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-xs text-muted-foreground uppercase tracking-wider">Updated</span>
                  <span className="text-xl font-bold text-blue-600">{pipelineStatus.tenders_updated ?? 0}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-xs text-muted-foreground uppercase tracking-wider">Errors</span>
                  <span className="text-xl font-bold text-destructive">{pipelineStatus.errors_count ?? 0}</span>
                </div>
              </div>
              {pollError && (
                <p className="text-sm text-destructive">{pollError}</p>
              )}
            </div>
          )}
        </div>
      </section>

      {/* SECTION C: Manual single-URL ingest */}
      <section className="flex flex-col gap-4">
        <h3 className="text-xl font-semibold border-b border-border pb-2">Manual Single-URL Ingest</h3>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Job Ingest */}
          <div className="bg-card border border-border rounded-xl p-6 flex flex-col gap-4">
            <div>
              <h4 className="font-medium text-lg">Ingest Job URL</h4>
              <p className="text-sm text-muted-foreground mt-1">
                Paste a link to a job posting (e.g. LinkedIn, GoZambiaJobs). It will be parsed and sent to the Review Queue.
              </p>
            </div>
            <div className="flex flex-col gap-2">
              <label className="text-sm font-medium">Job URL <span className="text-destructive">*</span></label>
              <Input
                placeholder="https://..."
                value={jobUrl}
                onChange={(e) => setJobUrl(e.target.value)}
                disabled={ingestingJob}
              />
            </div>
            <Button onClick={handleJobIngest} disabled={!jobUrl || ingestingJob} className="w-fit">
              {ingestingJob ? "Ingesting..." : <><LinkIcon className="w-4 h-4 mr-2" /> Ingest Job</>}
            </Button>

            {jobResult && (
              <div className="mt-2 bg-muted p-3 rounded-md text-sm border border-border flex flex-col gap-1">
                <p>
                  <strong>{jobResult.title || "(untitled)"}</strong>
                  {jobResult.company ? ` — ${jobResult.company}` : ""}
                </p>
                <p className="text-muted-foreground">Status: {jobResult.status}</p>
                <Link
                  href="/admin/jobs/review"
                  className="text-blue-600 hover:underline dark:text-blue-400 w-fit"
                >
                  Open review queue →
                </Link>
              </div>
            )}
          </div>

          {/* Tender PDF Ingest */}
          <div className="bg-card border border-border rounded-xl p-6 flex flex-col gap-4">
            <div>
              <h4 className="font-medium text-lg">Ingest Tender PDF</h4>
              <p className="text-sm text-muted-foreground mt-1">
                Paste a link to a raw PDF to extract tender information.
              </p>
            </div>
            <div className="flex flex-col gap-2">
              <label className="text-sm font-medium">PDF URL <span className="text-destructive">*</span></label>
              <Input
                placeholder="https://..."
                value={tenderPdfUrl}
                onChange={(e) => setTenderPdfUrl(e.target.value)}
                disabled={ingestingTender}
              />
            </div>
            <div className="flex flex-col gap-2">
              <label className="text-sm font-medium">Procuring Entity</label>
              <Input
                placeholder="e.g. Ministry of Health"
                value={tenderPdfEntity}
                onChange={(e) => setTenderPdfEntity(e.target.value)}
                disabled={ingestingTender}
              />
            </div>
            <Button onClick={handleTenderPdfIngest} disabled={!tenderPdfUrl || ingestingTender} className="w-fit">
              {ingestingTender ? "Extracting..." : <><LinkIcon className="w-4 h-4 mr-2" /> Process PDF</>}
            </Button>

            {tenderPdfResult && (
              <div className="mt-2 bg-muted p-3 rounded-md text-sm border border-border">
                <p>Inserted: <strong>{tenderPdfResult.inserted}</strong></p>
                <p>Updated: <strong>{tenderPdfResult.updated}</strong></p>
                {tenderPdfResult.errors?.length > 0 && (
                  <p className="text-destructive mt-1">Errors: {tenderPdfResult.errors.length}</p>
                )}
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Modals */}
      {showConfirmModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 backdrop-blur-sm">
          <div className="bg-card border border-border rounded-xl p-6 max-w-md w-full shadow-lg flex flex-col gap-4">
            <h3 className="text-lg font-bold">Confirm Pipeline Run</h3>
            <p className="text-sm text-muted-foreground">
              This will scrape all active procurement sources. Estimated runtime: 15-30 minutes.
              Are you sure you want to continue?
            </p>
            <div className="flex justify-end gap-2 mt-4">
              <Button variant="outline" onClick={() => setShowConfirmModal(false)}>Cancel</Button>
              <Button variant="destructive" onClick={handleStartPipeline} disabled={pipelineStarting}>
                {pipelineStarting ? "Starting..." : "Start Pipeline"}
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
