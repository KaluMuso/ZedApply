/**
 * Business profile API client (PR Z4 / fixes broken /settings/business-profile route).
 *
 * Backend contract: apps/backend/app/api/v1/business_profile.py + schemas/business_profiles.py
 *   GET    /business-profile        → BusinessProfile | 404
 *   PUT    /business-profile        → BusinessProfile (upsert; required fields enforced on first create)
 *   DELETE /business-profile        → 204
 *
 * Mirrors the Pydantic shapes exactly so the next backend change surfaces as a TS error,
 * not a silent ?? 0 fallback (per the frontend_backend_contract_drift rule).
 */

import { apiFetch, ApiError } from "./api";

export interface BusinessProfile {
  id: string;
  company_name: string;
  phone_number: string;
  industry_tags: string[];
  operating_provinces: string[];
  company_bio: string | null;
  created_at: string;
  updated_at: string;
}

export interface BusinessProfileUpsert {
  company_name?: string;
  phone_number?: string;
  industry_tags?: string[];
  operating_provinces?: string[];
  company_bio?: string | null;
}

export const businessProfileApi = {
  /** Returns null when the user hasn't set up a profile yet (backend 404). */
  get: async (token: string): Promise<BusinessProfile | null> => {
    try {
      return await apiFetch<BusinessProfile>("/business-profile", { token });
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) return null;
      throw err;
    }
  },

  /** Idempotent upsert. First call must include all base fields; later calls can be partial. */
  upsert: (token: string, body: BusinessProfileUpsert) =>
    apiFetch<BusinessProfile>("/business-profile", {
      token,
      method: "PUT",
      body,
    }),

  remove: (token: string) =>
    apiFetch<void>("/business-profile", {
      token,
      method: "DELETE",
    }),
};

export const ZAMBIAN_PROVINCES = [
  "Central",
  "Copperbelt",
  "Eastern",
  "Luapula",
  "Lusaka",
  "Muchinga",
  "Northern",
  "North-Western",
  "Southern",
  "Western",
] as const;

export const COMMON_INDUSTRY_TAGS = [
  "Agriculture",
  "Banking & Finance",
  "Construction",
  "Consulting",
  "Education",
  "Energy & Utilities",
  "Government",
  "Healthcare",
  "ICT",
  "Logistics & Transport",
  "Manufacturing",
  "Mining",
  "NGO / Development",
  "Professional Services",
  "Retail",
  "Telecommunications",
  "Tourism & Hospitality",
] as const;
