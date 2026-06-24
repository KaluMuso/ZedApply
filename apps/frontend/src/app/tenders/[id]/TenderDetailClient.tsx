"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  CalendarDays,
  Lock,
  MapPin,
  Mail,
  Phone,
  User as UserIcon,
  ShieldCheck,
  ShieldAlert,
  FileText,
  ExternalLink,
  ArrowLeft,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import {
  type TenderPublicPreview,
  type TenderResponse,
  daysUntil,
  formatNgwee,
  formatRange,
  tenders as tendersApi,
} from "@/lib/tenders-api";
import { authPath } from "@/lib/auth-paths";

interface Props {
  tenderId: string;
  initialPublic?: TenderPublicPreview | null;
}

function SignInCard({
  title,
  helperText,
  returnPath,
}: {
  title: string;
  helperText: string;
  returnPath: string;
}) {
  return (
    <div className="rounded-xl border bg-muted/30 p-5">
      <div className="flex items-center justify-between mb-2">
        <h3 className="font-semibold text-sm">{title}</h3>
        <Lock className="h-4 w-4 text-muted-foreground" />
      </div>
      <p className="text-sm text-muted-foreground">{helperText}</p>
      <Link
        href={authPath(returnPath)}
        className="mt-3 inline-block text-sm font-medium underline underline-offset-4"
      >
        Sign in to view →
      </Link>
    </div>
  );
}

function MetaItem({
  label,
  value,
}: {
  label: string;
  value: React.ReactNode;
}) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-muted-foreground font-medium">
        {label}
      </div>
      <div className="text-sm mt-0.5">{value ?? "—"}</div>
    </div>
  );
}

function GatedCard({
  title,
  helperText,
  children,
}: {
  title: string;
  helperText: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border bg-muted/30 p-5">
      <div className="flex items-center justify-between mb-2">
        <h3 className="font-semibold text-sm">{title}</h3>
        <Lock className="h-4 w-4 text-muted-foreground" />
      </div>
      <p className="text-sm text-muted-foreground">{helperText}</p>
      {children}
      <Link
        href="/pricing#tenders"
        className="mt-3 inline-block text-sm font-medium underline underline-offset-4"
      >
        See Tender Pro plans →
      </Link>
    </div>
  );
}

export default function TenderDetailClient({ tenderId, initialPublic = null }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const { token, isAuthenticated, isLoading: authLoading } = useAuth();

  const [tender, setTender] = useState<TenderResponse | null>(null);
  const [loading, setLoading] = useState(!initialPublic);
  const [error, setError] = useState<string | null>(null);

  const preview = initialPublic;
  const view = tender ?? preview;

  const fetchDetail = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const data = await tendersApi.get(tenderId, token);
      setTender(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError("This tender could not be found. It may have been removed.");
      } else if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        router.push(authPath(`/tenders/${tenderId}`));
        return;
      } else {
        setError((err as Error).message ?? "Failed to load tender.");
      }
    } finally {
      setLoading(false);
    }
  }, [tenderId, token, router]);

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated) {
      if (!preview) {
        router.push(authPath(`/tenders/${tenderId}`));
      }
      return;
    }
    fetchDetail();
  }, [authLoading, isAuthenticated, fetchDetail, router, tenderId, preview]);

  if (authLoading || (loading && !view)) {
    return (
      <div className="container mx-auto max-w-4xl py-12 px-4">
        <div className="h-8 w-2/3 bg-muted animate-pulse rounded mb-4" />
        <div className="h-4 w-1/3 bg-muted animate-pulse rounded mb-8" />
        <div className="h-40 bg-muted animate-pulse rounded-xl" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="container mx-auto max-w-3xl py-12 px-4">
        <Link
          href="/tenders"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:underline mb-4"
        >
          <ArrowLeft className="h-3 w-3" /> Back to tenders
        </Link>
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-rose-900 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-200">
          {error}
        </div>
      </div>
    );
  }

  if (!view) return null;

  const closingDays = daysUntil(view.closing_date);
  const closingLabel =
    closingDays == null
      ? "Date TBC"
      : closingDays < 0
        ? `Closed ${Math.abs(closingDays)} day${closingDays === -1 ? "" : "s"} ago`
        : closingDays === 0
          ? "Closes today"
          : `Closes in ${closingDays} day${closingDays === 1 ? "" : "s"}`;

  const isVerified = view.authenticity_status === "verified";
  const isUnverified = view.authenticity_status === "unverified";
  const showTierGated = Boolean(tender?.tier_gated);
  const showSignInGate = !isAuthenticated && !tender;

  return (
    <div className="container mx-auto max-w-4xl py-8 px-4">
      <Link
        href="/tenders"
        className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:underline mb-4"
      >
        <ArrowLeft className="h-3 w-3" /> Back to tenders
      </Link>

      {/* Header */}
      <div className="rounded-2xl border bg-card p-6 sm:p-8 mb-6">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight leading-snug">
              {view.title}
            </h1>
            <p className="text-sm text-muted-foreground mt-2">
              {view.procuring_entity}
              {view.procuring_entity_verified ? (
                <span className="ml-2 text-emerald-600 dark:text-emerald-400 text-xs font-medium">
                  · Verified procurer
                </span>
              ) : null}
            </p>
          </div>
          {isVerified ? (
            <span className="shrink-0 inline-flex items-center gap-1 rounded-full bg-emerald-100 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300 px-2.5 py-1 text-xs font-medium">
              <ShieldCheck className="h-3 w-3" /> Verified
            </span>
          ) : isUnverified ? (
            <span className="shrink-0 inline-flex items-center gap-1 rounded-full bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 px-2.5 py-1 text-xs font-medium">
              <ShieldAlert className="h-3 w-3" /> Pending verification
            </span>
          ) : null}
        </div>

        {/* Quick chips */}
        <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
          <span
            className={
              "inline-flex items-center gap-1 rounded-md px-2 py-1 font-medium " +
              (closingDays != null && closingDays >= 0 && closingDays <= 7
                ? "bg-amber-100 text-amber-900 dark:bg-amber-950/40 dark:text-amber-300"
                : closingDays != null && closingDays < 0
                  ? "bg-rose-100 text-rose-800 dark:bg-rose-950/40 dark:text-rose-300"
                  : "bg-muted text-foreground/70")
            }
          >
            <CalendarDays className="h-3 w-3" />
            {closingLabel}
          </span>
          <span className="inline-flex items-center gap-1 rounded-md bg-muted px-2 py-1 text-foreground/70">
            <MapPin className="h-3 w-3" />
            {view.province}
          </span>
          {view.sector ? (
            <span className="rounded-md bg-muted px-2 py-1 text-foreground/70">
              {view.sector}
            </span>
          ) : null}
          {tender?.tender_type ? (
            <span className="rounded-md bg-muted px-2 py-1 text-foreground/70">
              {tender.tender_type}
            </span>
          ) : null}
        </div>
      </div>

      {/* Metadata grid */}
      {tender ? (
        <div className="rounded-2xl border bg-card p-6 mb-6 grid grid-cols-2 sm:grid-cols-3 gap-5">
          <MetaItem label="Reference" value={tender.reference_number ?? "—"} />
          <MetaItem
            label="Closing date"
            value={new Date(tender.closing_date).toLocaleDateString("en-ZM")}
          />
          <MetaItem
            label="Opening date"
            value={
              tender.opening_date
                ? new Date(tender.opening_date).toLocaleDateString("en-ZM")
                : "—"
            }
          />
          <MetaItem
            label="Pre-bid meeting"
            value={
              tender.pre_bid_meeting_at
                ? new Date(tender.pre_bid_meeting_at).toLocaleString("en-ZM")
                : "—"
            }
          />
          <MetaItem label="Funding source" value={tender.funding_source ?? "—"} />
          <MetaItem
            label="Estimated value"
            value={formatRange(
              tender.estimated_value_min_ngwee,
              tender.estimated_value_max_ngwee,
            )}
          />
          <MetaItem
            label="Bid security"
            value={
              tender.bid_security_amount_ngwee != null
                ? `${formatNgwee(tender.bid_security_amount_ngwee)} ${
                    tender.bid_security_currency ?? ""
                  }`.trim()
                : "—"
            }
          />
          <MetaItem
            label="Document fee"
            value={
              tender.document_fee_ngwee != null
                ? formatNgwee(tender.document_fee_ngwee)
                : "—"
            }
          />
          {tender.source_url ? (
            <MetaItem
              label="Source"
              value={
                <a
                  className="inline-flex items-center gap-1 underline underline-offset-4"
                  href={tender.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Source posting <ExternalLink className="h-3 w-3" />
                </a>
              }
            />
          ) : null}
        </div>
      ) : (
        <div className="rounded-2xl border bg-card p-6 mb-6 grid grid-cols-2 sm:grid-cols-3 gap-5">
          <MetaItem label="Reference" value={view.reference_number ?? "—"} />
          <MetaItem
            label="Closing date"
            value={new Date(view.closing_date).toLocaleDateString("en-ZM")}
          />
          {view.category ? (
            <MetaItem label="Category" value={view.category} />
          ) : null}
          {view.source_url ? (
            <MetaItem
              label="Source"
              value={
                <a
                  className="inline-flex items-center gap-1 underline underline-offset-4"
                  href={view.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Source posting <ExternalLink className="h-3 w-3" />
                </a>
              }
            />
          ) : null}
        </div>
      )}

      {/* Description / scope */}
      {view.description || view.scope_of_work ? (
        <div className="rounded-2xl border bg-card p-6 mb-6">
          <h2 className="font-semibold text-base mb-3">Overview</h2>
          {view.description ? (
            <p className="text-sm whitespace-pre-wrap leading-relaxed">
              {view.description}
            </p>
          ) : null}
          {view.scope_of_work ? (
            <div className="mt-4">
              <h3 className="font-medium text-sm mb-1">Scope of work</h3>
              <p className="text-sm whitespace-pre-wrap leading-relaxed text-foreground/80">
                {view.scope_of_work}
              </p>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Eligibility + evaluation criteria (tier-gated) */}
      <div className="grid gap-4 md:grid-cols-2 mb-6">
        {showSignInGate ? (
          <>
            <SignInCard
              title="Eligibility criteria"
              helperText="Sign in to see who can bid on this tender."
              returnPath={pathname}
            />
            <SignInCard
              title="Evaluation criteria"
              helperText="Sign in to see how bids are scored."
              returnPath={pathname}
            />
          </>
        ) : showTierGated ? (
          <>
            <GatedCard
              title="Eligibility criteria"
              helperText="Upgrade to a Tender Pro plan to see who can bid on this tender."
            />
            <GatedCard
              title="Evaluation criteria"
              helperText="Upgrade to a Tender Pro plan to see how bids are scored."
            />
          </>
        ) : (
          <>
            {tender?.eligibility_criteria ? (
              <div className="rounded-2xl border bg-card p-5">
                <h3 className="font-semibold text-sm mb-2">Eligibility criteria</h3>
                <p className="text-sm whitespace-pre-wrap text-foreground/80">
                  {tender.eligibility_criteria}
                </p>
              </div>
            ) : null}

            {tender?.evaluation_criteria ? (
              <div className="rounded-2xl border bg-card p-5">
                <h3 className="font-semibold text-sm mb-2">Evaluation criteria</h3>
                <p className="text-sm whitespace-pre-wrap text-foreground/80">
                  {tender.evaluation_criteria}
                </p>
              </div>
            ) : null}
          </>
        )}
      </div>

      {/* Contact card */}
      {showSignInGate ? (
        <SignInCard
          title="Procurement contact"
          helperText="Sign in to message the procuring officer directly."
          returnPath={pathname}
        />
      ) : showTierGated ? (
        <GatedCard
          title="Procurement contact"
          helperText="Upgrade to a Tender Pro plan to message the procuring officer directly."
        />
      ) : tender?.contact_name || tender?.contact_email || tender?.contact_phone ? (
        <div className="rounded-2xl border bg-card p-6 mb-6">
          <h3 className="font-semibold text-base mb-3">Procurement contact</h3>
          <div className="space-y-2 text-sm">
            {tender.contact_name ? (
              <div className="flex items-center gap-2">
                <UserIcon className="h-4 w-4 text-muted-foreground" />
                <span>{tender.contact_name}</span>
              </div>
            ) : null}
            {tender.contact_email ? (
              <div className="flex items-center gap-2">
                <Mail className="h-4 w-4 text-muted-foreground" />
                <a
                  className="underline underline-offset-4"
                  href={`mailto:${tender.contact_email}`}
                >
                  {tender.contact_email}
                </a>
              </div>
            ) : null}
            {tender.contact_phone ? (
              <div className="flex items-center gap-2">
                <Phone className="h-4 w-4 text-muted-foreground" />
                <a
                  className="underline underline-offset-4"
                  href={`tel:${tender.contact_phone}`}
                >
                  {tender.contact_phone}
                </a>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* Documents */}
      {showSignInGate ? (
        <div className="mb-6">
          <SignInCard
            title="Tender documents"
            helperText="Sign in to download the official tender pack (RFP / IFT, drawings, BOQ)."
            returnPath={pathname}
          />
        </div>
      ) : showTierGated ? (
        <div className="mb-6">
          <GatedCard
            title="Tender documents"
            helperText="Upgrade to download the official tender pack (RFP / IFT, drawings, BOQ)."
          />
        </div>
      ) : tender?.document_urls && tender.document_urls.length > 0 ? (
        <div className="rounded-2xl border bg-card p-6 mb-6">
          <h3 className="font-semibold text-base mb-3">Tender documents</h3>
          <ul className="space-y-2">
            {tender.document_urls.map((doc, i) => (
              <li key={i}>
                <a
                  className="inline-flex items-center gap-2 text-sm underline underline-offset-4"
                  href={doc.url ?? "#"}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <FileText className="h-4 w-4" />
                  {doc.name ?? `Document ${i + 1}`}
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
