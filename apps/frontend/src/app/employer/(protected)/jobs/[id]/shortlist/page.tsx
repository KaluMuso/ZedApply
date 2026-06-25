"use client";

import Script from "next/script";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { employer, profile, type JobShortlist, type JobShortlistCandidate } from "@/lib/api";
import {
  getLencoScriptUrl,
  isLencoReady,
  openLencoCheckout,
  setLencoMerchantLabel,
} from "@/lib/lenco";
import type { LencoPayOptions } from "@/types/lenco-pay";

const LENCO_SCRIPT = getLencoScriptUrl();

function kwacha(ngwee: number) {
  return ngwee / 100;
}

function CandidateCard({
  candidate,
  unlocking,
  onUnlock,
}: {
  candidate: JobShortlistCandidate;
  unlocking: boolean;
  onUnlock: (id: string) => void;
}) {
  return (
    <li className="rounded-lg border p-4 space-y-2">
      <div className="flex flex-wrap justify-between gap-2">
        <div>
          <p className="font-medium">
            {candidate.unlocked
              ? candidate.full_name || candidate.headline || "Candidate"
              : candidate.headline || "Matched candidate"}
          </p>
          <p className="text-xs text-muted-foreground">
            Score {Math.round(candidate.match_score)}%
            {candidate.location ? ` · ${candidate.location}` : ""}
            {candidate.years_experience != null ? ` · ${candidate.years_experience}y exp` : ""}
          </p>
        </div>
        {!candidate.unlocked ? (
          <button
            type="button"
            disabled={unlocking}
            onClick={() => onUnlock(candidate.candidate_id)}
            className="rounded-lg border px-3 py-1.5 text-sm font-medium hover:bg-muted/30 disabled:opacity-50"
          >
            {unlocking ? "Unlocking…" : "Unlock (1 credit)"}
          </button>
        ) : (
          <span className="text-xs text-green-700 bg-green-50 px-2 py-0.5 rounded-full self-start">
            Unlocked
          </span>
        )}
      </div>
      {candidate.match_hint ? (
        <p className="text-xs text-muted-foreground">{candidate.match_hint}</p>
      ) : null}
      {candidate.skills.length > 0 ? (
        <p className="text-xs">{candidate.skills.slice(0, 6).join(" · ")}</p>
      ) : null}
      {candidate.unlocked ? (
        <div className="text-sm pt-2 border-t space-y-1">
          {candidate.phone ? <p>Phone: {candidate.phone}</p> : null}
          {candidate.email ? <p>Email: {candidate.email}</p> : null}
        </div>
      ) : null}
    </li>
  );
}

export default function JobShortlistPage() {
  const params = useParams();
  const jobId = typeof params.id === "string" ? params.id : "";
  const { token, user } = useAuth();

  const [data, setData] = useState<JobShortlist | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [unlockingId, setUnlockingId] = useState<string | null>(null);
  const [paying, setPaying] = useState(false);
  const [lencoReady, setLencoReady] = useState(false);

  const refresh = useCallback(() => {
    if (!token || !jobId) return;
    setLoading(true);
    void employer
      .jobShortlist(token, jobId)
      .then(setData)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load shortlist");
      })
      .finally(() => setLoading(false));
  }, [token, jobId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function handleUnlock(candidateId: string) {
    if (!token) return;
    setUnlockingId(candidateId);
    setMessage(null);
    try {
      const result = await employer.unlockShortlistCandidate(token, jobId, candidateId);
      setMessage(result.message);
      refresh();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Unlock failed");
    } finally {
      setUnlockingId(null);
    }
  }

  async function buyCredits() {
    if (!token || !isLencoReady()) return;
    setPaying(true);
    setMessage(null);
    try {
      const checkout = await employer.shortlistCheckout(token);
      const prof = await profile.get(token).catch(() => null);
      const email =
        prof?.email?.trim() || `employer+${user?.id?.slice(0, 8) ?? "user"}@zedapply.com`;

      setLencoMerchantLabel(checkout.label);
      const lencoOptions: LencoPayOptions = {
        key: checkout.public_key,
        label: checkout.label,
        reference: checkout.reference,
        email,
        amount: kwacha(checkout.amount_ngwee),
        currency: "ZMW",
        channels: ["card", "mobile-money"],
        onSuccess: async (response) => {
          try {
            const result = await employer.verifyShortlistPayment(token, {
              reference: response.reference,
            });
            setMessage(result.message);
            refresh();
          } catch (err) {
            setMessage(err instanceof Error ? err.message : "Verification failed");
          } finally {
            setPaying(false);
          }
        },
        onClose: () => setPaying(false),
      };
      openLencoCheckout(lencoOptions);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Checkout failed");
      setPaying(false);
    }
  }

  return (
    <div className="space-y-6">
      <Script src={LENCO_SCRIPT} onLoad={() => setLencoReady(true)} strategy="afterInteractive" />

      <div>
        <Link href="/employer/jobs" className="text-sm text-muted-foreground hover:underline">
          ← Back to jobs
        </Link>
        <h1 className="text-lg font-semibold mt-2">
          {data?.job_title ?? "Matched candidates"}
        </h1>
        <p className="text-sm text-muted-foreground mt-1">
          Qualified matches for your listing. Unlock contact details with shortlist credits
          (K2,500 = 20 unlocks).
        </p>
      </div>

      {data ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span>
            <strong>{data.credits_balance}</strong> credits remaining
          </span>
          <span className="text-muted-foreground">
            {data.unlocked_count}/{data.total} unlocked
          </span>
          <button
            type="button"
            disabled={!lencoReady || paying}
            onClick={() => void buyCredits()}
            className="rounded-lg border px-3 py-1.5 text-sm font-medium hover:bg-muted/30 disabled:opacity-50"
          >
            {paying ? "Opening payment…" : "Buy 20 credits — K2,500"}
          </button>
        </div>
      ) : null}

      {error ? <p className="text-sm text-destructive">{error}</p> : null}
      {message ? <p className="text-sm">{message}</p> : null}

      {loading ? (
        <div className="space-y-3 animate-pulse">
          <div className="h-20 rounded-lg border bg-muted/40" />
          <div className="h-20 rounded-lg border bg-muted/40" />
        </div>
      ) : data && data.candidates.length === 0 ? (
        <div className="rounded-lg border p-6 text-center">
          <p className="text-sm text-muted-foreground">
            No matched candidates yet. Matches appear as job seekers upload CVs and get scored
            against this role.
          </p>
        </div>
      ) : data ? (
        <ul className="space-y-3">
          {data.candidates.map((c) => (
            <CandidateCard
              key={c.candidate_id}
              candidate={c}
              unlocking={unlockingId === c.candidate_id}
              onUnlock={(id) => void handleUnlock(id)}
            />
          ))}
        </ul>
      ) : null}
    </div>
  );
}
