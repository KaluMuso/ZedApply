/**
 * Internships API client ΓÇö mirrors apps/backend/app/api/v1/internships.py.
 */

import { apiFetch } from "./api";
import type { EmploymentType, WorkArrangement } from "./api";

export interface InternshipListItem {
  id: string;
  title: string;
  company: string | null;
  location: string | null;
  employment_type: EmploymentType | null;
  work_arrangement: WorkArrangement | null;
  salary_min: number | null;
  salary_max: number | null;
  currency: string | null;
  closing_date: string | null;
  source_url: string | null;
  apply_url: string | null;
  created_at: string | null;
}

export interface InternshipListResponse {
  items: InternshipListItem[];
  next_offset: number | null;
  total: number | null;
}

export interface InternshipListParams {
  location?: string;
  q?: string;
  verified_only?: boolean;
  offset?: number;
  limit?: number;
}

function buildQueryString(params: InternshipListParams): string {
  const q = new URLSearchParams();
  if (params.location) q.set("location", params.location);
  if (params.q) q.set("q", params.q);
  if (params.verified_only) q.set("verified_only", "true");
  if (params.offset) q.set("offset", String(params.offset));
  if (params.limit) q.set("limit", String(params.limit));
  return q.toString();
}

export const internships = {
  list: (params: InternshipListParams = {}) => {
    const qs = buildQueryString(params);
    return apiFetch<InternshipListResponse>(`/internships${qs ? `?${qs}` : ""}`);
  },
};