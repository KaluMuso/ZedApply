"use client";

import Link from "next/link";
import { MapPin } from "lucide-react";
import { Avatar } from "@/components/ui/Avatar";
import {
  AuthenticityBadge,
  ClosingCountdownPill,
} from "@/components/tenders/tenderBadges";
import { ZaqaBadge } from "@/components/ZaqaBadge";
import { type TenderListItem, daysUntil, formatRange } from "@/lib/tenders-api";
import { cn } from "@/lib/utils";

interface TenderCardProps {
  tender: TenderListItem;
  /**
   * When true, render the card inline (e.g. inside a list of mixed
   * content). Otherwise wraps it in a Link to /tenders/[id].
   */
  inline?: boolean;
}

/** True when the closing date is in the past (unknown dates count as open). */
export function isTenderClosed(tender: Pick<TenderListItem, "closing_date">): boolean {
  const d = daysUntil(tender.closing_date);
  return d != null && d < 0;
}

export default function TenderCard({ tender, inline = false }: TenderCardProps) {
  // Estimated value range — show only when at least one bound exists.
  const hasValueRange =
    tender.estimated_value_min_ngwee != null || tender.estimated_value_max_ngwee != null;

  // Past closing date: grey the card out. The closed state is also conveyed
  // in text by the "Closed" countdown pill — never by colour/opacity alone.
  const closed = isTenderClosed(tender);

  const body = (
    <div className="flex flex-col gap-3 p-5 sm:p-6">
      {/* Header row: procurer avatar + title + authenticity badge */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          {/* Initials avatar mirrors JobCard's company anchor. */}
          <Avatar name={tender.procuring_entity || "ZC"} size={40} />
          <div className="min-w-0">
            <h3
              className={cn(
                "text-base sm:text-lg font-semibold leading-tight line-clamp-2",
                closed ? "text-muted-foreground" : "text-foreground",
              )}
            >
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
        </div>
        <AuthenticityBadge status={tender.authenticity_status} />
      </div>

      {/* Meta row: closing, province, sector */}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground">
        <ClosingCountdownPill closingDate={tender.closing_date} />
        <ZaqaBadge required={tender.requires_zaqa} />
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
        <div
          className={cn(
            "text-xs sm:text-sm",
            closed ? "text-muted-foreground" : "text-foreground/80",
          )}
        >
          <span className="text-muted-foreground">Estimated value: </span>
          <span className="font-medium">
            {formatRange(tender.estimated_value_min_ngwee, tender.estimated_value_max_ngwee)}
          </span>
        </div>
      ) : null}
    </div>
  );

  if (inline) {
    return (
      <div
        className={cn("rounded-xl border bg-card", closed && "opacity-60")}
        data-testid="tender-card"
      >
        {body}
      </div>
    );
  }

  return (
    <Link
      href={`/tenders/${tender.id}`}
      className={cn(
        "block rounded-xl border bg-card transition hover:border-foreground/20 hover:shadow-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        closed && "opacity-60",
      )}
      data-testid="tender-card"
    >
      {body}
    </Link>
  );
}
