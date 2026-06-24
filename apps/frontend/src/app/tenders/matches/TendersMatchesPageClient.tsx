"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { Icon } from "@/components/ui/Icon";
import { EmptyState } from "@/components/shared/EmptyState";
import { apiFetch, ApiError } from "@/lib/api";
import { businessProfileApi } from "@/lib/business-profile-api";
import { authPath } from "@/lib/auth-paths";

export interface TenderMatch {
  tender_id: string;
  procuring_entity: string;
  title: string;
  similarity: number;
  final_score: number;
  // Card-render fields returned by the match_tenders RPC. Kept nullable so a
  // stale/partial RPC (e.g. before migration 136 is applied) degrades to a
  // dash instead of rendering "Closes Invalid Date" / empty badges.
  category?: string | null;
  province?: string | null;
  closing_date?: string | null;
  source_url?: string | null;
  requirements?: string | null;
}

function formatClosingDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const ts = new Date(iso).getTime();
  if (Number.isNaN(ts)) return "—";
  return new Date(ts).toLocaleDateString();
}

export default function TendersMatchesPageClient() {
  const router = useRouter();
  const { token, isAuthenticated } = useAuth();

  const [tenders, setTenders] = useState<TenderMatch[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  /**
   * PR Z4a: track whether the user is missing a business profile separately
   * from match-fetch errors. The /tenders/matches RPC returns 404 in that
   * case; older code lumped it in with `error` and always rendered an
   * "Edit Business Profile" CTA, which confused users whose profile was
   * fine but inventory was empty.
   */
  const [needsProfile, setNeedsProfile] = useState(false);

  useEffect(() => {
    if (!isAuthenticated) {
      router.push(authPath("/tenders/matches"));
      return;
    }

    const fetchMatches = async () => {
      try {
        setLoading(true);
        setError(null);
        setNeedsProfile(false);

        // Probe whether the user has a business profile FIRST. Avoids the
        // 404-from-matches ambiguity (which could mean "no profile" or
        // "no eligible tenders" depending on the backend code path).
        const profile = await businessProfileApi.get(token || "");
        if (!profile) {
          setNeedsProfile(true);
          setTenders([]);
          return;
        }

        const data = await apiFetch<TenderMatch[]>("/tenders/matches", {
          token: token || undefined,
        });
        setTenders(data || []);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          // Matches endpoint reports 404 → treat as "no profile yet" so the
          // user gets the right CTA. (The probe above should catch this
          // first, but defence-in-depth.)
          setNeedsProfile(true);
          setTenders([]);
        } else {
          const msg =
            err instanceof ApiError
              ? err.detail
              : (err as Error).message ?? "Failed to load tender matches.";
          setError(msg);
        }
      } finally {
        setLoading(false);
      }
    };

    fetchMatches();
  }, [token, isAuthenticated, router]);

  if (loading) {
    return (
      <div className="container py-12 flex flex-col items-center justify-center min-h-[50vh]">
        <div
          className="animate-spin rounded-full h-10 w-10 border-b-2 border-primary"
          style={{ borderColor: "var(--primary)" }}
        ></div>
        <p
          className="mt-4 text-sm font-medium"
          style={{ color: "var(--muted)" }}
        >
          Matching tenders for your business...
        </p>
      </div>
    );
  }

  return (
    <div className="container py-8 max-w-5xl">
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-8 gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight mb-2">
            My Tender Matches
          </h1>
          <p
            className="text-sm font-medium"
            style={{ color: "var(--muted)" }}
          >
            AI-matched procurement contracts tailored to your business profile capabilities.
          </p>
          <p className="text-sm mt-2">
            <Link href="/tenders" className="underline">
              ← Browse all tenders
            </Link>
          </p>
        </div>
      </div>

      {error && (
        <div
          className="p-4 mb-6 rounded-lg border flex items-center gap-3"
          style={{
            background: "var(--danger-bg)",
            borderColor: "var(--danger-border)",
          }}
        >
          <span style={{ color: "var(--danger)" }}>
            <Icon name="x" className="h-5 w-5" />
          </span>
          <p className="text-sm font-medium" style={{ color: "var(--danger)" }}>
            {error}
          </p>
        </div>
      )}

      {/*
        PR Z4a — three states, not two:
          1. needsProfile         → "Set up your business profile" CTA → /settings/business-profile
          2. tenders.length === 0 → "We're adding tenders weekly" with /tenders link, NO profile CTA
          3. tenders found        → list
      */}
      {needsProfile ? (
        <EmptyState
          title="Set up your business profile"
          description="Tell us about your business — industries, operating provinces, capabilities — so we can match you with the right procurement opportunities."
          ctaText="Set up business profile"
          ctaHref="/settings/business-profile"
        />
      ) : tenders.length === 0 ? (
        <EmptyState
          title="No matching tenders yet"
          description="Your business profile looks good. We're actively adding tender opportunities every week — check back soon, or browse all open tenders to see what's currently live."
          ctaText="Browse all tenders"
          ctaHref="/tenders"
        />
      ) : (
        <div className="grid gap-4">
          {tenders.map((tender) => (
            <Link
              key={tender.tender_id}
              href={`/tenders/${tender.tender_id}`}
              className="p-6 rounded-xl border flex flex-col md:flex-row md:items-center justify-between gap-6 transition-all hover:border-foreground/20"
              style={{
                background: "var(--card-bg)",
                borderColor: "var(--border)",
              }}
            >
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-2">
                  {tender.category ? (
                    <span
                      className="text-xs px-2 py-0.5 rounded-full font-medium"
                      style={{
                        background: "var(--muted-bg)",
                        color: "var(--muted)",
                      }}
                    >
                      {tender.category}
                    </span>
                  ) : null}
                  {tender.province ? (
                    <span
                      className="text-xs px-2 py-0.5 rounded-full font-medium flex items-center gap-1"
                      style={{
                        background: "var(--muted-bg)",
                        color: "var(--muted)",
                      }}
                    >
                      <Icon name="map" size={12} />
                      {tender.province}
                    </span>
                  ) : null}
                </div>
                <h3 className="text-lg font-bold mb-1">{tender.title}</h3>
                <p
                  className="text-sm font-semibold mb-3"
                  style={{ color: "var(--primary)" }}
                >
                  {tender.procuring_entity}
                </p>
                {tender.requirements && (
                  <p
                    className="text-xs line-clamp-2"
                    style={{ color: "var(--muted)" }}
                  >
                    <strong>Requirements:</strong> {tender.requirements}
                  </p>
                )}
              </div>

              <div
                className="flex md:flex-col items-end justify-between md:justify-center gap-4 border-t md:border-t-0 pt-4 md:pt-0 border-dashed"
                style={{ borderColor: "var(--border)" }}
              >
                <div className="flex items-center gap-2">
                  <div className="flex flex-col items-end">
                    <span
                      className="text-xs font-medium"
                      style={{ color: "var(--muted)" }}
                    >
                      Match Score
                    </span>
                    <span
                      className="text-lg font-extrabold"
                      style={{
                        color:
                          tender.final_score >= 70
                            ? "var(--success)"
                            : "var(--warning)",
                      }}
                    >
                      {Math.round(tender.final_score)}%
                    </span>
                  </div>
                </div>

                <div
                  className="flex items-center gap-2 text-xs font-medium"
                  style={{ color: "var(--muted)" }}
                >
                  <Icon name="calendar" size={13} />
                  <span>Closes {formatClosingDate(tender.closing_date)}</span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
