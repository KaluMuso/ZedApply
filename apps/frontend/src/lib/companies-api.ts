/**
 * Companies API client (PR Y1c).
 *
 * Mirrors apps/backend/app/schemas/companies.py — keep in sync.
 * Anonymous responses exclude careers_page_url + email_contacts;
 * admin response is a superset added in PR Y1e.
 */

import { apiFetch } from "./api";
import type { Job } from "./api";

export type CompanySizeBand =
  | "micro"
  | "small"
  | "medium"
  | "large"
  | "very_large"
  | "unknown";

export interface CompanyPublic {
  id: string;
  name: string;
  slug: string;
  industry: string | null;
  application_method: string | null;
  provinces: string[];
  districts: string[];
  employee_count_band: CompanySizeBand;
  raw_employee_count: string | null;
  linkedin_url: string | null;
  facebook_url: string | null;
  website: string | null;
  vacancy_frequency: string | null;
  summary: string | null;
  logo_storage_path: string | null;
  /** Browser-ready logo URL (uploaded asset or website favicon fallback). */
  logo_url: string | null;
  is_active: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface CompanyListResponse {
  items: CompanyPublic[];
  next_offset: number | null;
  total: number | null;
}

export interface CompanyJobsResponse {
  company: CompanyPublic;
  open_jobs: Job[];
  closed_jobs: Job[];
  open_count: number;
  closed_count: number;
}

export interface CompanyListParams {
  industry?: string;
  province?: string;
  employee_count_band?: CompanySizeBand;
  q?: string;
  offset?: number;
  limit?: number;
}

function buildQueryString(params: CompanyListParams): string {
  const q = new URLSearchParams();
  if (params.industry) q.set("industry", params.industry);
  if (params.province) q.set("province", params.province);
  if (params.employee_count_band)
    q.set("employee_count_band", params.employee_count_band);
  if (params.q) q.set("q", params.q);
  if (params.offset) q.set("offset", String(params.offset));
  if (params.limit) q.set("limit", String(params.limit));
  return q.toString();
}

export const companies = {
  list: (params: CompanyListParams = {}) => {
    const qs = buildQueryString(params);
    return apiFetch<CompanyListResponse>(`/companies${qs ? `?${qs}` : ""}`);
  },
  get: (slug: string) => apiFetch<CompanyPublic>(`/companies/${slug}`),
  jobs: (slug: string) =>
    apiFetch<CompanyJobsResponse>(`/companies/${slug}/jobs`),
};

/**
 * Pick the best logo URL from a company record.
 * Prefer the API-computed logo_url; fall back to legacy absolute paths.
 */
export function companyLogoUrl(
  company: Pick<CompanyPublic, "logo_url" | "logo_storage_path">,
): string | null {
  if (company.logo_url) return company.logo_url;
  const path = company.logo_storage_path?.trim();
  if (path && /^https?:\/\//i.test(path)) return path;
  return null;
}

// ── Display helpers ─────────────────────────────────────────────────────

export const SIZE_BAND_LABEL: Record<CompanySizeBand, string> = {
  micro: "Micro (1-9)",
  small: "Small (10-49)",
  medium: "Medium (50-249)",
  large: "Large (250-999)",
  very_large: "Very Large (1,000+)",
  unknown: "Size not disclosed",
};

/** URL-safe slug — must match apps/backend/app/services/companies_csv.py::slugify */
export function slugifyCompanyName(name: string): string {
  if (!name) return "";
  return name
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}
