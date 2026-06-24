"use client";

import { X } from "lucide-react";
import { cn } from "@/lib/utils";
import type { TenderAuthenticityStatus } from "@/lib/tenders-api";

const PROVINCES = [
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
] as const;

const SECTORS = [
  "Construction",
  "ICT",
  "Health",
  "Agriculture",
  "Education",
  "Energy",
  "Transport",
  "Consultancy",
  "Goods",
] as const;

const CLOSING_CHIPS: Array<{ label: string; value: number | null }> = [
  { label: "Any time", value: null },
  { label: "7 days", value: 7 },
  { label: "30 days", value: 30 },
  { label: "90 days", value: 90 },
];

export type TendersFilterState = {
  q: string;
  sector: string;
  province: string;
  authStatus: TenderAuthenticityStatus | "";
  closingWithin: number | null;
};

type Props = TendersFilterState & {
  onChange: (patch: Partial<TendersFilterState>) => void;
  onReset: () => void;
  activeCount: number;
};

export function TendersFilters({
  q,
  sector,
  province,
  authStatus,
  closingWithin,
  onChange,
  onReset,
  activeCount,
}: Props) {
  return (
    <div className="rounded-xl border border-border bg-surface-elevated/60 dark:bg-surface-dark-elevated/40 p-4 sm:p-5 space-y-4 mb-6">
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div className="relative flex-1">
          <label htmlFor="tender-search" className="sr-only">
            Search tenders
          </label>
          <input
            id="tender-search"
            type="search"
            placeholder="Search title or procurer…"
            value={q}
            onChange={(e) => onChange({ q: e.target.value })}
            className="h-11 w-full rounded-lg border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </div>
        {activeCount > 0 ? (
          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center justify-center gap-1.5 h-11 px-3 rounded-lg border text-sm font-medium hover:bg-muted/50 shrink-0"
          >
            <X className="h-4 w-4" aria-hidden />
            Clear filters ({activeCount})
          </button>
        ) : null}
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1.5">
          <span className="text-xs font-medium text-muted-foreground">Province</span>
          <select
            aria-label="Province"
            value={province}
            onChange={(e) => onChange({ province: e.target.value })}
            className="h-10 w-full rounded-lg border border-input bg-background px-2 text-sm"
          >
            <option value="">All provinces</option>
            {PROVINCES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1.5">
          <span className="text-xs font-medium text-muted-foreground">Sector</span>
          <select
            aria-label="Sector"
            value={sector}
            onChange={(e) => onChange({ sector: e.target.value })}
            className="h-10 w-full rounded-lg border border-input bg-background px-2 text-sm"
          >
            <option value="">All sectors</option>
            {SECTORS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1.5">
          <span className="text-xs font-medium text-muted-foreground">Verification</span>
          <select
            aria-label="Verification"
            value={authStatus}
            onChange={(e) =>
              onChange({ authStatus: e.target.value as TenderAuthenticityStatus | "" })
            }
            className="h-10 w-full rounded-lg border border-input bg-background px-2 text-sm"
          >
            <option value="">All listings</option>
            <option value="verified">Verified only</option>
            <option value="unverified">Pending verification</option>
          </select>
        </label>
      </div>

      <div className="space-y-2">
        <span className="text-xs font-medium text-muted-foreground">Closing within</span>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Closing within">
          {CLOSING_CHIPS.map((chip) => {
            const active = closingWithin === chip.value;
            return (
              <button
                key={chip.label}
                type="button"
                aria-pressed={active}
                onClick={() => onChange({ closingWithin: chip.value })}
                className={cn(
                  "rounded-full px-3 py-1.5 text-xs font-medium border transition-colors",
                  active
                    ? "bg-primary text-primary-foreground border-primary"
                    : "bg-background hover:bg-muted/50 border-input",
                )}
              >
                {chip.label}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
