"use client";

import Link from "next/link";
import { CalendarDays, MapPin, ShieldCheck, ShieldAlert } from "lucide-react";
import {
  type TenderAuthenticityStatus,
  type TenderListItem,
  daysUntil,
  formatRange,
} from "@/lib/tenders-api";

interface TenderCardProps {
  tender: TenderListItem;
  /**
   * When true, render the card inline (e.g. inside a list of mixed
   * content). Otherwise wraps it in a Link to /tenders/[id].
   */
  inline?: boolean;
}

function authenticityBadge(
  status: TenderAuthenticityStatus,
): { label: string; tone: "ok" | "warn" | "info"; Icon: typeof ShieldCheck } | null {
  switch (status) {
    case "verified":
      return { label: "Verified", tone: "ok", Icon: ShieldCheck };
    case "unverified":
      return { label: "Pending verification", tone: "info", Icon: ShieldAlert };
    case "suspicious":
    case "fraudulent":
      // RLS hides these from non-admins, so this branch is admin-only.
      return { label: "Flagged", tone: "warn", Icon: ShieldAlert };
    default:
      return null;
  }
}

function closingChip(closing: string): { label: string; tone: "default" | "warn" | "danger" } {
  const d = daysUntil(closing);
  if (d == null) return { label: "Closing date TBC", tone: "default" };
  if (d < 0) return { label: "Closed", tone: "danger" };
  if (d === 0) return { label: "Closes today", tone: "danger" };
  if (d <= 7) return { label: `Closes in ${d}d`, tone: "warn" };
  return { label: `Closes in ${d}d`, tone: "default" };
}

export default function TenderCard({ tender, inline = false }: TenderCardProps) {
  const badge = authenticityBadge(tender.authenticity_status);
  const close = closingChip(tender.closing_date);

  // Estimated value range — show only when at least one bound exists.
  const hasValueRange =
    tender.estimated_value_min_ngwee != null || tender.estimated_value_max_ngwee != null;

  const body = (
    <div className="flex flex-col gap-3 p-5 sm:p-6">
      {/* Header row: title + authenticity badge */}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-base sm:text-lg font-semibold text-foreground leading-tight line-clamp-2">
            {tender.title}
          </h3>
          <p className="text-sm text-muted-foreground mt-1 line-clamp-1">
            {tender.procuring_entity}
            {tender.procuring_entity_verified ? (
              <span className="ml-1 text-xs text-emerald-600 dark:text-emerald-400">
                · Verified procurer
              </span>
            ) : null}
          </p>
        </div>
        {badge ? (
          <span
            className={
              "shrink-0 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium " +
              (badge.tone === "ok"
                ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300"
                : badge.tone === "warn"
                  ? "bg-amber-100 text-amber-900 dark:bg-amber-950/40 dark:text-amber-300"
                  : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300")
            }
          >
            <badge.Icon className="h-3 w-3" />
            {badge.label}
          </span>
        ) : null}
      </div>

      {/* Meta row: closing, province, sector */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground">
        <span
          className={
            "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 font-medium " +
            (close.tone === "danger"
              ? "bg-rose-100 text-rose-800 dark:bg-rose-950/40 dark:text-rose-300"
              : close.tone === "warn"
                ? "bg-amber-100 text-amber-900 dark:bg-amber-950/40 dark:text-amber-300"
                : "bg-muted text-foreground/70")
          }
        >
          <CalendarDays className="h-3 w-3" />
          {close.label}
        </span>
        <span className="inline-flex items-center gap-1">
          <MapPin className="h-3 w-3" />
          {tender.province}
        </span>
        {tender.sector ? <span>· {tender.sector}</span> : null}
        {tender.tender_type ? <span>· {tender.tender_type}</span> : null}
        {tender.reference_number ? (
          <span className="font-mono text-[11px] opacity-70">
            · Ref {tender.reference_number}
          </span>
        ) : null}
      </div>

      {/* Footer row: estimated value */}
      {hasValueRange ? (
        <div className="text-xs sm:text-sm text-foreground/80">
          <span className="text-muted-foreground">Estimated value: </span>
          <span className="font-medium">
            {formatRange(tender.estimated_value_min_ngwee, tender.estimated_value_max_ngwee)}
          </span>
        </div>
      ) : null}
    </div>
  );

  if (inline) {
    return <div className="rounded-xl border bg-card">{body}</div>;
  }

  return (
    <Link
      href={`/tenders/${tender.id}`}
      className="block rounded-xl border bg-card transition hover:border-foreground/20 hover:shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      {body}
    </Link>
  );
}
