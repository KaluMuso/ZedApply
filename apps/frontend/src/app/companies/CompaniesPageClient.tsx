"use client";

import { useCallback, useEffect, useState } from "react";
import { useSearchParams, useRouter, usePathname } from "next/navigation";
import CompanyCard from "@/components/companies/CompanyCard";
import {
  companies as companiesApi,
  type CompanyPublic,
  type CompanySizeBand,
  SIZE_BAND_LABEL,
} from "@/lib/companies-api";
import { ApiError } from "@/lib/api";

const _PAGE_SIZE = 24;

const ZAMBIAN_PROVINCES = [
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
];

const COMMON_INDUSTRIES = [
  "Banking",
  "Mining",
  "Government",
  "Telecommunications",
  "Energy",
  "Healthcare",
  "Education",
  "NGO",
  "Manufacturing",
  "Retail",
  "Logistics",
  "Professional Services",
];

const SIZE_BANDS: CompanySizeBand[] = [
  "micro",
  "small",
  "medium",
  "large",
  "very_large",
];

export default function CompaniesPageClient() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [q, setQ] = useState(searchParams.get("q") ?? "");
  const [industry, setIndustry] = useState(searchParams.get("industry") ?? "");
  const [province, setProvince] = useState(searchParams.get("province") ?? "");
  const [sizeBand, setSizeBand] = useState<CompanySizeBand | "">(
    (searchParams.get("employee_count_band") as CompanySizeBand | null) ?? "",
  );
  const [offset, setOffset] = useState<number>(
    Number(searchParams.get("offset") ?? "0"),
  );

  const [items, setItems] = useState<CompanyPublic[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const syncUrl = useCallback(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (industry) params.set("industry", industry);
    if (province) params.set("province", province);
    if (sizeBand) params.set("employee_count_band", sizeBand);
    if (offset > 0) params.set("offset", String(offset));
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [pathname, router, q, industry, province, sizeBand, offset]);

  const fetchPage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await companiesApi.list({
        q: q || undefined,
        industry: industry || undefined,
        province: province || undefined,
        employee_count_band: sizeBand || undefined,
        offset,
        limit: _PAGE_SIZE,
      });
      setItems(data.items);
      setTotal(data.total);
      setNextOffset(data.next_offset);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : (err as Error).message ?? "Failed to load companies.";
      setError(msg);
      setItems([]);
      setNextOffset(null);
    } finally {
      setLoading(false);
    }
  }, [q, industry, province, sizeBand, offset]);

  useEffect(() => {
    const t = setTimeout(() => {
      syncUrl();
      fetchPage();
    }, 200);
    return () => clearTimeout(t);
  }, [syncUrl, fetchPage]);

  function resetOffset() {
    if (offset !== 0) setOffset(0);
  }

  return (
    <div className="container mx-auto max-w-6xl py-8 px-4">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="text-3xl font-bold tracking-tight mb-1">Employers</h1>
          <p className="text-sm text-muted-foreground">
            Companies hiring across Zambia — industry, headcount, footprint,
            and direct social links.
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-xl border bg-card p-4 mb-6 grid gap-3 md:grid-cols-[1fr_auto_auto_auto]">
        <input
          type="search"
          aria-label="Search companies"
          placeholder="Search name or summary…"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-3 text-sm"
        />
        <select
          aria-label="Industry"
          value={industry}
          onChange={(e) => {
            setIndustry(e.target.value);
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-2 text-sm"
        >
          <option value="">All industries</option>
          {COMMON_INDUSTRIES.map((i) => (
            <option key={i} value={i}>
              {i}
            </option>
          ))}
        </select>
        <select
          aria-label="Province"
          value={province}
          onChange={(e) => {
            setProvince(e.target.value);
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-2 text-sm"
        >
          <option value="">All provinces</option>
          {ZAMBIAN_PROVINCES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select
          aria-label="Company size"
          value={sizeBand}
          onChange={(e) => {
            setSizeBand(e.target.value as CompanySizeBand | "");
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-2 text-sm"
        >
          <option value="">Any size</option>
          {SIZE_BANDS.map((b) => (
            <option key={b} value={b}>
              {SIZE_BAND_LABEL[b]}
            </option>
          ))}
        </select>
      </div>

      <div className="flex items-center justify-between text-sm text-muted-foreground mb-3">
        <span>
          {loading
            ? "Loading…"
            : total != null
              ? `${total.toLocaleString()} employer${total === 1 ? "" : "s"}`
              : `${items.length} result${items.length === 1 ? "" : "s"}`}
        </span>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 mb-4 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-200">
          {error}
        </div>
      ) : null}

      {!loading && items.length === 0 ? (
        <div className="rounded-xl border bg-card p-10 text-center">
          <p className="text-base font-medium">No employers match these filters.</p>
          <p className="text-sm text-muted-foreground mt-1">
            Try removing the industry or province filter.
          </p>
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((c) => (
            <CompanyCard key={c.id} company={c} />
          ))}
        </div>
      )}

      {(offset > 0 || nextOffset != null) && !loading ? (
        <div className="mt-6 flex items-center justify-between">
          <button
            type="button"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - _PAGE_SIZE))}
            className="h-9 px-3 rounded-md border text-sm disabled:opacity-40"
          >
            ← Previous
          </button>
          <span className="text-xs text-muted-foreground">
            Showing {offset + 1}–{offset + items.length}
            {total != null ? ` of ${total}` : ""}
          </span>
          <button
            type="button"
            disabled={nextOffset == null}
            onClick={() => setOffset(nextOffset ?? offset)}
            className="h-9 px-3 rounded-md border text-sm disabled:opacity-40"
          >
            Next →
          </button>
        </div>
      ) : null}
    </div>
  );
}
