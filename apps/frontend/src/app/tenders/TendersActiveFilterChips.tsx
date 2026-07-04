"use client";

import { X } from "lucide-react";
import { Pill } from "@/components/ui/pill";
import type { TenderAuthenticityStatus } from "@/lib/tenders-api";
import type { TendersFilterState } from "./TendersFilters";

// Mirrors the <select> option copy in TendersFilters so the chip reads
// the same as the control that set it. Suspicious/fraudulent can only
// arrive via a crafted URL (admin-only per RLS) — label them plainly.
const AUTH_STATUS_LABELS: Record<TenderAuthenticityStatus, string> = {
  verified: "Verified only",
  unverified: "Pending verification",
  suspicious: "Suspicious",
  fraudulent: "Fraudulent",
};

interface ChipSpec {
  key: string;
  label: string;
  clear: Partial<TendersFilterState>;
}

type Props = TendersFilterState & {
  onChange: (patch: Partial<TendersFilterState>) => void;
};

/** Removable chips for each active filter. Renders nothing when idle. */
export function TendersActiveFilterChips({
  q,
  sector,
  province,
  authStatus,
  closingWithin,
  onChange,
}: Props) {
  const chips: ChipSpec[] = [];
  if (q.trim()) chips.push({ key: "q", label: `“${q.trim()}”`, clear: { q: "" } });
  if (province) chips.push({ key: "province", label: province, clear: { province: "" } });
  if (sector) chips.push({ key: "sector", label: sector, clear: { sector: "" } });
  if (authStatus) {
    chips.push({
      key: "authStatus",
      label: AUTH_STATUS_LABELS[authStatus],
      clear: { authStatus: "" },
    });
  }
  if (closingWithin != null) {
    chips.push({
      key: "closingWithin",
      label: `Closing within ${closingWithin} days`,
      clear: { closingWithin: null },
    });
  }

  if (chips.length === 0) return null;

  return (
    <div className="mb-4 flex flex-wrap items-center gap-2" aria-label="Active filters">
      {chips.map((chip) => (
        <Pill key={chip.key} className="gap-1.5 pr-1">
          {chip.label}
          <button
            type="button"
            onClick={() => onChange(chip.clear)}
            aria-label={`Remove filter: ${chip.label}`}
            className="rounded-full p-0.5 hover:bg-muted/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-3 w-3" aria-hidden />
          </button>
        </Pill>
      ))}
    </div>
  );
}
