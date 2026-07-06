"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams, useRouter, usePathname } from "next/navigation";
import { FileSearch, ShieldCheck, Sparkles } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { authPath } from "@/lib/auth-paths";
import TenderCard, { isTenderClosed } from "@/components/tenders/TenderCard";
import { EmptyState } from "@/components/shared/EmptyState";
import { Pagination } from "@/components/ui/Pagination";
import {
  type TenderAuthenticityStatus,
  type TenderListItem,
  tenders as tendersApi,
} from "@/lib/tenders-api";
import { ApiError } from "@/lib/api";
import { TendersFilters } from "./TendersFilters";
import { TendersActiveFilterChips } from "./TendersActiveFilterChips";
import { TenderListSkeleton } from "./TenderListSkeleton";

const PAGE_SIZE = 20;

function countActiveFilters(input: {
  q: string;
  sector: string;
  province: string;
  authStatus: string;
  closingWithin: number | null;
}): number {
  let n = 0;
  if (input.q.trim()) n += 1;
  if (input.sector) n += 1;
  if (input.province) n += 1;
  if (input.authStatus) n += 1;
  if (input.closingWithin != null) n += 1;
  return n;
}

export default function TendersPageClient() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { isAuthenticated } = useAuth();

  const [q, setQ] = useState(searchParams.get("q") ?? "");
  const [sector, setSector] = useState(searchParams.get("sector") ?? "");
  const [province, setProvince] = useState(searchParams.get("province") ?? "");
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

  const activeFilterCount = useMemo(
    () => countActiveFilters({ q, sector, province, authStatus, closingWithin }),
    [q, sector, province, authStatus, closingWithin],
  );

  // Closed tenders sink below open ones within the page. Client-side only —
  // the server query/order is untouched; sort() is stable so the backend
  // ordering is preserved inside each group.
  const sortedItems = useMemo(
    () =>
      [...items].sort(
        (a, b) => Number(isTenderClosed(a)) - Number(isTenderClosed(b)),
      ),
    [items],
  );

  const syncUrl = useCallback(() => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (sector) params.set("sector", sector);
    if (province) params.set("province", province);
    if (authStatus) params.set("authenticity_status", authStatus);
    if (closingWithin != null) params.set("closing_within_days", String(closingWithin));
    if (offset > 0) params.set("offset", String(offset));
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [pathname, router, q, sector, province, authStatus, closingWithin, offset]);

  const fetchPage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await tendersApi.list({
        q: q || undefined,
        sector: sector || undefined,
        province: province || undefined,
        authenticity_status: authStatus || undefined,
        closing_within_days: closingWithin ?? undefined,
        offset,
        limit: PAGE_SIZE,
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
  }, [q, sector, province, authStatus, closingWithin, offset]);

  useEffect(() => {
    const t = setTimeout(() => {
      syncUrl();
      void fetchPage();
    }, 200);
    return () => clearTimeout(t);
  }, [syncUrl, fetchPage]);

  function resetFilters() {
    setQ("");
    setSector("");
    setProvince("");
    setAuthStatus("");
    setClosingWithin(null);
    setOffset(0);
  }

  function patchFilters(
    patch: Partial<{
      q: string;
      sector: string;
      province: string;
      authStatus: TenderAuthenticityStatus | "";
      closingWithin: number | null;
    }>,
  ) {
    if ("q" in patch) setQ(patch.q ?? "");
    if ("sector" in patch) setSector(patch.sector ?? "");
    if ("province" in patch) setProvince(patch.province ?? "");
    if ("authStatus" in patch) setAuthStatus(patch.authStatus ?? "");
    if ("closingWithin" in patch) setClosingWithin(patch.closingWithin ?? null);
    setOffset(0);
  }

  const resultLabel = loading
    ? "Loading tenders…"
    : total != null
      ? `${total.toLocaleString()} tender${total === 1 ? "" : "s"}`
      : `${items.length} result${items.length === 1 ? "" : "s"}`;

  // Offset-based API → 1-indexed pages for the numbered Pagination
  // control. When the backend omits `total`, fall back to what we can
  // infer: there's at least one more page whenever next_offset is set.
  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const totalPages =
    total != null
      ? Math.max(1, Math.ceil(total / PAGE_SIZE))
      : nextOffset != null
        ? page + 1
        : page;

  return (
    <div className="container mx-auto max-w-6xl py-8 px-4 pb-16">
      <header className="mb-8">
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="max-w-2xl">
            <p className="text-xs font-medium uppercase tracking-wider text-primary mb-2">
              Procurement intelligence
            </p>
            <h1 className="font-serif text-3xl sm:text-4xl font-bold tracking-tight text-ink dark:text-ink-dark">
              Tender opportunities
            </h1>
            <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
              Government, NGO, and private-sector bids across Zambia — with verification badges
              and closing-date filters so you can focus on winnable opportunities.
            </p>
          </div>
          <div className="flex flex-col sm:flex-row gap-2 shrink-0">
            {isAuthenticated ? (
              <Link
                href="/tenders/matches"
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-primary text-primary-foreground px-4 py-2.5 text-sm font-medium hover:opacity-90"
              >
                <Sparkles className="h-4 w-4" aria-hidden />
                AI matches for my business
              </Link>
            ) : (
              <Link
                href={authPath("/tenders/matches")}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-primary text-primary-foreground px-4 py-2.5 text-sm font-medium hover:opacity-90"
              >
                Sign in for tender matches
              </Link>
            )}
          </div>
        </div>

        <ul className="mt-6 flex flex-wrap gap-2 text-xs text-muted-foreground">
          <li className="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 bg-background">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" aria-hidden />
            Verified &amp; sourced listings
          </li>
          <li className="inline-flex items-center gap-1.5 rounded-full border px-3 py-1 bg-background">
            <FileSearch className="h-3.5 w-3.5" aria-hidden />
            Filter by province &amp; sector
          </li>
        </ul>
      </header>

      <TendersFilters
        q={q}
        sector={sector}
        province={province}
        authStatus={authStatus}
        closingWithin={closingWithin}
        activeCount={activeFilterCount}
        onReset={resetFilters}
        onChange={patchFilters}
      />

      <TendersActiveFilterChips
        q={q}
        sector={sector}
        province={province}
        authStatus={authStatus}
        closingWithin={closingWithin}
        onChange={patchFilters}
      />

      <div className="flex items-center justify-between text-sm text-muted-foreground mb-4">
        <span aria-live="polite">{resultLabel}</span>
      </div>

      {error ? (
        <div
          className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 mb-4 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-200"
          role="alert"
        >
          {error}
        </div>
      ) : null}

      {loading ? (
        <TenderListSkeleton />
      ) : items.length === 0 ? (
        <EmptyState
          icon={FileSearch}
          title={
            activeFilterCount > 0
              ? "No tenders match these filters"
              : "No open tenders right now"
          }
          description={
            activeFilterCount > 0
              ? "Try widening the closing window, clearing the sector filter, or searching with fewer keywords."
              : "New procurement notices are ingested regularly from public portals. Check back soon, or set up AI matching for your business profile."
          }
          ctaText={isAuthenticated ? "View AI tender matches" : "Sign in for tender matches"}
          ctaHref={isAuthenticated ? "/tenders/matches" : authPath("/tenders/matches")}
          secondaryCtaText={activeFilterCount > 0 ? "Reset filters" : undefined}
          onSecondaryCtaClick={activeFilterCount > 0 ? resetFilters : undefined}
          className="my-4"
        />
      ) : (
        <div className="grid gap-3">
          {sortedItems.map((t) => (
            <TenderCard key={t.id} tender={t} />
          ))}
        </div>
      )}

      {!loading && totalPages > 1 ? (
        <Pagination
          page={page}
          totalPages={totalPages}
          onChange={(p) => setOffset((p - 1) * PAGE_SIZE)}
        />
      ) : null}
    </div>
  );
}
