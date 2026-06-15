"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter, usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";
import TenderCard from "@/components/tenders/TenderCard";
import {
  type TenderAuthenticityStatus,
  type TenderListItem,
  tenders as tendersApi,
} from "@/lib/tenders-api";
import { ApiError } from "@/lib/api";

const _PAGE_SIZE = 20;

// Closing-window quick filters (days). Tied to the backend ge=1 / le=365
// bounds. "Any" = no filter; the others are common bid-prep windows.
const CLOSING_WINDOW_OPTIONS: Array<{ label: string; value: number | null }> = [
  { label: "Any", value: null },
  { label: "7 days", value: 7 },
  { label: "30 days", value: 30 },
  { label: "90 days", value: 90 },
];

const AUTHENTICITY_OPTIONS: Array<{ label: string; value: TenderAuthenticityStatus | "" }> = [
  { label: "All", value: "" },
  { label: "Verified only", value: "verified" },
  { label: "Pending verification", value: "unverified" },
];

export default function TendersPageClient() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { isAuthenticated } = useAuth();

  // URL-derived filter state. Keeping it in the URL means filters
  // survive refresh + sharing.
  const [q, setQ] = useState(searchParams.get("q") ?? "");
  const [sector, setSector] = useState(searchParams.get("sector") ?? "");
  const [province, setProvince] = useState(searchParams.get("province") ?? "");
  const [tenderType, setTenderType] = useState(searchParams.get("tender_type") ?? "");
  const [authStatus, setAuthStatus] = useState<TenderAuthenticityStatus | "">(
    (searchParams.get("authenticity_status") as TenderAuthenticityStatus | null) ?? "",
  );
  const [closingWithin, setClosingWithin] = useState<number | null>(
    searchParams.get("closing_within_days")
      ? Number(searchParams.get("closing_within_days"))
      : null,
  );
  const [offset, setOffset] = useState<number>(Number(searchParams.get("offset") ?? "0"));

  const [items, setItems] = useState<TenderListItem[]>([]);
  const [total, setTotal] = useState<number | null>(null);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Sync URL when filters change. Keeps shareable state, lets back/forward work.
  const syncUrl = useCallback(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (sector) params.set("sector", sector);
    if (province) params.set("province", province);
    if (tenderType) params.set("tender_type", tenderType);
    if (authStatus) params.set("authenticity_status", authStatus);
    if (closingWithin != null) params.set("closing_within_days", String(closingWithin));
    if (offset > 0) params.set("offset", String(offset));
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [pathname, router, q, sector, province, tenderType, authStatus, closingWithin, offset]);

  const fetchPage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await tendersApi.list({
        q: q || undefined,
        sector: sector || undefined,
        province: province || undefined,
        tender_type: tenderType || undefined,
        authenticity_status: authStatus || undefined,
        closing_within_days: closingWithin ?? undefined,
        offset,
        limit: _PAGE_SIZE,
      });
      setItems(data.items);
      setTotal(data.total);
      setNextOffset(data.next_offset);
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.detail : (err as Error).message ?? "Failed to load tenders.";
      setError(msg);
      setItems([]);
      setNextOffset(null);
    } finally {
      setLoading(false);
    }
  }, [q, sector, province, tenderType, authStatus, closingWithin, offset]);

  // Debounce text-input fetches; commit-style filters (selects) fire immediately.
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
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="text-3xl font-bold tracking-tight mb-1">Tender opportunities</h1>
          <p className="text-sm text-muted-foreground">
            Browse active procurement opportunities across Zambia. Verified, unverified, and
            sourced from public portals.
          </p>
        </div>
        {isAuthenticated ? (
          <Link
            href="/tenders/matches"
            className="text-sm font-medium underline underline-offset-4 hover:opacity-80"
          >
            View AI matches for my business →
          </Link>
        ) : null}
      </div>

      {/* Filters */}
      <div className="rounded-xl border bg-card p-4 mb-6 grid gap-3 md:grid-cols-[1fr_auto_auto_auto_auto]">
        <input
          type="search"
          aria-label="Search tenders"
          placeholder="Search title or procurer…"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-3 text-sm"
        />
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
          {[
            "National",
            "Lusaka",
            "Copperbelt",
            "Central",
            "Eastern",
            "Luapula",
            "Muchinga",
            "Northern",
            "North-Western",
            "Southern",
            "Western",
          ].map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select
          aria-label="Sector"
          value={sector}
          onChange={(e) => {
            setSector(e.target.value);
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-2 text-sm"
        >
          <option value="">All sectors</option>
          {/* Sectors are admin-curated; for now a small hardcoded set
              based on the most common ZPPA categories. Will move to a
              tier_config-like sector_options table in a follow-up. */}
          {[
            "Construction",
            "ICT",
            "Health",
            "Agriculture",
            "Education",
            "Energy",
            "Transport",
            "Consultancy",
            "Goods",
          ].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select
          aria-label="Closing within"
          value={closingWithin == null ? "" : String(closingWithin)}
          onChange={(e) => {
            setClosingWithin(e.target.value ? Number(e.target.value) : null);
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-2 text-sm"
        >
          {CLOSING_WINDOW_OPTIONS.map((opt) => (
            <option key={opt.label} value={opt.value == null ? "" : String(opt.value)}>
              Closing {opt.label.toLowerCase()}
            </option>
          ))}
        </select>
        <select
          aria-label="Verification"
          value={authStatus}
          onChange={(e) => {
            setAuthStatus(e.target.value as TenderAuthenticityStatus | "");
            resetOffset();
          }}
          className="h-10 rounded-md border border-input bg-background px-2 text-sm"
        >
          {AUTHENTICITY_OPTIONS.map((opt) => (
            <option key={opt.value || "all"} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      {/* Header strip */}
      <div className="flex items-center justify-between text-sm text-muted-foreground mb-3">
        <span>
          {loading
            ? "Loading…"
            : total != null
              ? `${total.toLocaleString()} tender${total === 1 ? "" : "s"}`
              : `${items.length} result${items.length === 1 ? "" : "s"}`}
        </span>
        {tenderType ? (
          <span>
            Type filter: <strong>{tenderType}</strong>
            <button
              type="button"
              className="ml-2 underline"
              onClick={() => {
                setTenderType("");
                resetOffset();
              }}
            >
              clear
            </button>
          </span>
        ) : null}
      </div>

      {/* Error */}
      {error ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 mb-4 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-200">
          {error}
        </div>
      ) : null}

      {/* List */}
      {!loading && items.length === 0 ? (
        <div className="rounded-xl border bg-card p-10 text-center">
          <p className="text-base font-medium">No tenders match these filters.</p>
          <p className="text-sm text-muted-foreground mt-1">
            Try widening the closing window or clearing the sector filter.
          </p>
        </div>
      ) : (
        <div className="grid gap-3">
          {items.map((t) => (
            <TenderCard key={t.id} tender={t} />
          ))}
        </div>
      )}

      {/* Pagination */}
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
