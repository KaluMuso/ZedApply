/**
 * Tenders API client (PR N4).
 *
 * Separate file from lib/api.ts so the tender feature can iterate without
 * triggering merge conflicts on the 80KB monolith. Imports the shared
 * `apiFetch` and ApiError so error semantics stay consistent.
 *
 * Mirrors apps/backend/app/schemas/tenders.py — keep in sync.
 */

import { apiFetch } from "./api";

// Backend enum at apps/backend/app/schemas/tenders.py::TenderAuthenticityStatus
export type TenderAuthenticityStatus =
  | "unverified"
  | "verified"
  | "suspicious"
  | "fraudulent";

// Lightweight card row from GET /tenders.
export interface TenderListItem {
  id: string;
  title: string;
  procuring_entity: string;
  procuring_entity_verified: boolean;
  category: string | null;
  sector: string | null;
  tender_type: string | null;
  funding_source: string | null;
  reference_number: string | null;
  province: string;
  closing_date: string;
  opening_date: string | null;
  pre_bid_meeting_at: string | null;
  estimated_value_min_ngwee: number | null;
  estimated_value_max_ngwee: number | null;
  bid_security_amount_ngwee: number | null;
  bid_security_currency: string | null;
  document_fee_ngwee: number | null;
  authenticity_status: TenderAuthenticityStatus;
  is_active: boolean;
  requires_zaqa?: boolean;
  created_at: string | null;
}

export interface TenderListResponse {
  items: TenderListItem[];
  next_offset: number | null;
  total: number | null;
}

/** SEO-safe preview from GET /tenders/{id}/public — no contacts or documents. */
export interface TenderPublicPreview {
  id: string;
  title: string;
  procuring_entity: string;
  procuring_entity_verified: boolean;
  reference_number: string | null;
  category: string | null;
  sector: string | null;
  province: string;
  closing_date: string;
  description: string | null;
  scope_of_work: string | null;
  authenticity_status: TenderAuthenticityStatus;
  source_url: string | null;
  is_active: boolean;
  requires_zaqa?: boolean;
}

// Tender document attachment shape. Backend stores as JSONB; we only
// read `name` and `url`.
export interface TenderDocument {
  name?: string;
  url?: string;
  size_bytes?: number;
}

// Full detail row from GET /tenders/{id}. Contact + documents +
// eligibility/evaluation criteria are null when the caller is on a
// free tier (per the `tier_gated` flag) — frontend should show an
// upgrade CTA in those slots.
export interface TenderResponse {
  id: string;
  title: string;
  procuring_entity: string;
  procuring_entity_verified: boolean;
  reference_number: string | null;
  category: string | null;
  sector: string | null;
  tender_type: string | null;
  funding_source: string | null;
  description: string | null;
  requirements: string | null;
  scope_of_work: string | null;
  eligibility_criteria: string | null;
  evaluation_criteria: string | null;
  bid_security_amount_ngwee: number | null;
  bid_security_currency: string | null;
  document_fee_ngwee: number | null;
  estimated_value_min_ngwee: number | null;
  estimated_value_max_ngwee: number | null;
  closing_date: string;
  opening_date: string | null;
  pre_bid_meeting_at: string | null;
  province: string;
  source_url: string | null;
  contact_name: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  document_urls: TenderDocument[] | null;
  authenticity_status: TenderAuthenticityStatus;
  authenticity_verified_at: string | null;
  authenticity_notes: string | null;
  tier_gated: boolean;
  is_active: boolean;
  requires_zaqa?: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface TenderListParams {
  sector?: string;
  tender_type?: string;
  province?: string;
  authenticity_status?: TenderAuthenticityStatus;
  closing_within_days?: number;
  q?: string;
  offset?: number;
  limit?: number;
}

// Row from public.tender_tier_config (PR N2). Read by /pricing for the
// tender plan cards.
export interface TenderTierRow {
  tier: string;
  display_name: string;
  price_ngwee: number;
  billing_period_days: number;
  sort_order: number;
  marketing_blurb: string | null;
  is_highlighted: boolean;
  can_view_contacts: boolean;
  can_view_documents: boolean;
  can_view_eligibility_criteria: boolean;
  can_view_evaluation_criteria: boolean;
  can_view_unverified: boolean;
  daily_match_alerts_cap: number;
}

function buildQueryString(params: TenderListParams): string {
  const q = new URLSearchParams();
  if (params.sector) q.set("sector", params.sector);
  if (params.tender_type) q.set("tender_type", params.tender_type);
  if (params.province) q.set("province", params.province);
  if (params.authenticity_status)
    q.set("authenticity_status", params.authenticity_status);
  if (params.closing_within_days != null)
    q.set("closing_within_days", String(params.closing_within_days));
  if (params.q) q.set("q", params.q);
  if (params.offset) q.set("offset", String(params.offset));
  if (params.limit) q.set("limit", String(params.limit));
  return q.toString();
}

export const tenders = {
  list: (params: TenderListParams = {}, token?: string) => {
    const qs = buildQueryString(params);
    return apiFetch<TenderListResponse>(
      `/tenders${qs ? `?${qs}` : ""}`,
      token ? { token } : {},
    );
  },

  getPublic: (tenderId: string) =>
    apiFetch<TenderPublicPreview>(`/tenders/${tenderId}/public`),

  get: (tenderId: string, token: string) =>
    apiFetch<TenderResponse>(`/tenders/${tenderId}`, { token }),
};

// Currency helpers shared between cards. Backend stores values as
// integer ngwee (1 ZMW = 100 ngwee).
export function formatNgwee(
  ngwee: number | null | undefined,
  options: { withCurrency?: boolean } = {},
): string {
  if (ngwee == null) return "—";
  const kwacha = ngwee / 100;
  const formatted = kwacha.toLocaleString("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  });
  return options.withCurrency === false ? formatted : `K${formatted}`;
}

export function formatRange(
  min: number | null | undefined,
  max: number | null | undefined,
): string {
  if (min == null && max == null) return "—";
  if (min == null) return `up to ${formatNgwee(max)}`;
  if (max == null) return `from ${formatNgwee(min)}`;
  if (min === max) return formatNgwee(min);
  return `${formatNgwee(min)} – ${formatNgwee(max)}`;
}

export function daysUntil(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return null;
  const now = Date.now();
  return Math.ceil((target - now) / (24 * 60 * 60 * 1000));
}
