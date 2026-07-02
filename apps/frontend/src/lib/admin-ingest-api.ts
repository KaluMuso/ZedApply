import { apiFetch } from "./api";

export interface CsvImportResponse {
  inserted: number;
  updated: number;
  skipped: number;
  errors: {
    index: number;
    title?: string;
    name?: string;
    reason: string;
  }[];
}

export interface TenderIngestPipelineStartResponse {
  run_id: string;
  status: string;
  started_at: string;
  sources_queued: number;
}

export interface TenderIngestPipelineStatusResponse {
  run_id: string;
  status: "running" | "complete" | "failed";
  started_at: string;
  finished_at: string | null;
  sources_queued: number;
  tenders_inserted: number;
  tenders_updated: number;
  errors_count: number;
}

export interface AdminIngestUrlResponse {
  id: string;
  status: string;
  title: string;
  company: string;
}

export interface TenderIngestPdfRequest {
  pdf_url: string;
  procuring_entity?: string;
  override_province?: string;
  authenticity_status?: string;
  source_url_override?: string;
}

export interface TenderIngestPdfResponse {
  inserted: number;
  updated: number;
  skipped: number;
  errors: string[];
  tenders: unknown[];
}

export interface CompanyLogoUploadResponse {
  storage_path: string;
  logo_url: string | null;
}

export const adminIngestApi = {
  importCompaniesCsv: (token: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiFetch<CsvImportResponse>("/admin/companies/import-csv", {
      method: "POST",
      token,
      body: formData,
    });
  },

  importProcurementSourcesCsv: (token: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiFetch<CsvImportResponse>("/admin/procurement-sources/import-csv", {
      method: "POST",
      token,
      body: formData,
    });
  },

  importTendersCsv: (token: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiFetch<CsvImportResponse>("/admin/tenders/import-csv", {
      method: "POST",
      token,
      body: formData,
    });
  },

  startTenderPipeline: (token: string) =>
    apiFetch<TenderIngestPipelineStartResponse>("/admin/tenders/ingest-pipeline", {
      method: "POST",
      token,
    }),

  getTenderPipelineStatus: (token: string, runId: string) =>
    apiFetch<TenderIngestPipelineStatusResponse>(`/admin/tenders/ingest-pipeline/${encodeURIComponent(runId)}`, {
      method: "GET",
      token,
    }),

  ingestJobUrl: (token: string, data: { url: string; parse_mode: string }) =>
    apiFetch<AdminIngestUrlResponse>("/admin/jobs/ingest-url", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),

  ingestTenderPdf: (token: string, data: TenderIngestPdfRequest) =>
    apiFetch<TenderIngestPdfResponse>("/admin/tenders/ingest-pdf", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),

  uploadCompanyLogo: (token: string, slug: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return apiFetch<CompanyLogoUploadResponse>(
      `/admin/companies/${encodeURIComponent(slug)}/logo`,
      {
        method: "POST",
        token,
        body: formData,
      },
    );
  },
};
