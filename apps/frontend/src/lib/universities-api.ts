import { apiFetch } from "@/lib/api";

export type University = {
  id: string;
  name: string;
  slug: string;
  short_name: string | null;
  type: "public" | "private" | "college" | "other";
  province: string | null;
  city: string | null;
  website: string | null;
};

export type UniversityListResponse = {
  items: University[];
  next_offset: number | null;
  total: number | null;
};

export async function listUniversities(opts?: {
  q?: string;
  province?: string;
  limit?: number;
}): Promise<UniversityListResponse> {
  const params = new URLSearchParams();
  if (opts?.q) params.set("q", opts.q);
  if (opts?.province) params.set("province", opts.province);
  if (opts?.limit != null) params.set("limit", String(opts.limit));
  const qs = params.toString();
  return apiFetch<UniversityListResponse>(`/universities${qs ? `?${qs}` : ""}`);
}
