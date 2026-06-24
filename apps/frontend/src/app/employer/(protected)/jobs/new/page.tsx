"use client";

import Script from "next/script";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { employer, profile } from "@/lib/api";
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

export default function EmployerNewJobPage() {
  const { token, user } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const payJobId = searchParams.get("pay");

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [location, setLocation] = useState("");
  const [applyUrl, setApplyUrl] = useState("");
  const [applyEmail, setApplyEmail] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [skills, setSkills] = useState("");

  const [lencoReady, setLencoReady] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [paying, setPaying] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [createdJobId, setCreatedJobId] = useState<string | null>(payJobId);

  const startPayment = useCallback(
    async (jobId: string) => {
      if (!token || !isLencoReady()) return;
      setPaying(true);
      setMessage(null);
      try {
        const checkout = await employer.jobCheckout(token, jobId);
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
              const result = await employer.verifyJobPayment(token, jobId, {
                reference: response.reference,
              });
              setMessage(result.message);
              router.push("/employer/jobs");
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
    },
    [token, user?.id, router],
  );

  useEffect(() => {
    if (payJobId && lencoReady && token) {
      void startPayment(payJobId);
    }
  }, [payJobId, lencoReady, token, startPayment]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setSubmitting(true);
    setMessage(null);
    try {
      const skillsList = skills
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const body: Parameters<typeof employer.createJob>[1] = {
        title: title.trim(),
        description: description.trim(),
        location: location.trim() || undefined,
        skills_required: skillsList.length ? skillsList : undefined,
      };
      if (applyUrl.trim()) body.apply_url = applyUrl.trim();
      else if (applyEmail.trim()) body.apply_email = applyEmail.trim();
      else if (contactPhone.trim()) body.contact_phone = contactPhone.trim();

      const job = await employer.createJob(token, body);
      setCreatedJobId(job.id);
      setMessage("Draft saved. Pay K500 to publish and start matching candidates.");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Could not create job");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6 max-w-xl">
      <Script src={LENCO_SCRIPT} onLoad={() => setLencoReady(true)} strategy="afterInteractive" />

      <div>
        <Link href="/employer/jobs" className="text-sm text-muted-foreground hover:underline">
          ← Back to jobs
        </Link>
        <h1 className="text-lg font-semibold mt-2">Post a job</h1>
        <p className="text-sm text-muted-foreground mt-1">
          K500 per listing · goes live after payment · matched to ZedApply candidates
        </p>
      </div>

      {!createdJobId ? (
        <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
          <label className="block space-y-1">
            <span className="text-sm font-medium">Job title</span>
            <input
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              placeholder="Senior Accountant"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">Description</span>
            <textarea
              required
              minLength={20}
              rows={6}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              placeholder="Role responsibilities, requirements, and how to apply…"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">Location</span>
            <input
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              placeholder="Lusaka"
            />
          </label>

          <label className="block space-y-1">
            <span className="text-sm font-medium">Skills (comma-separated)</span>
            <input
              value={skills}
              onChange={(e) => setSkills(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              placeholder="accounting, excel, sage"
            />
          </label>

          <fieldset className="space-y-3 rounded-lg border p-4">
            <legend className="text-sm font-medium px-1">How should candidates apply?</legend>
            <label className="block space-y-1">
              <span className="text-xs text-muted-foreground">Apply URL</span>
              <input
                type="url"
                value={applyUrl}
                onChange={(e) => {
                  setApplyUrl(e.target.value);
                  if (e.target.value) {
                    setApplyEmail("");
                    setContactPhone("");
                  }
                }}
                className="w-full rounded-lg border px-3 py-2 text-sm"
                placeholder="https://…"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs text-muted-foreground">Or apply email</span>
              <input
                type="email"
                value={applyEmail}
                onChange={(e) => {
                  setApplyEmail(e.target.value);
                  if (e.target.value) {
                    setApplyUrl("");
                    setContactPhone("");
                  }
                }}
                className="w-full rounded-lg border px-3 py-2 text-sm"
                placeholder="hr@company.co.zm"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs text-muted-foreground">Or contact phone (+260…)</span>
              <input
                value={contactPhone}
                onChange={(e) => {
                  setContactPhone(e.target.value);
                  if (e.target.value) {
                    setApplyUrl("");
                    setApplyEmail("");
                  }
                }}
                className="w-full rounded-lg border px-3 py-2 text-sm"
                placeholder="+260971234567"
              />
            </label>
          </fieldset>

          <button
            type="submit"
            disabled={submitting}
            className="rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium disabled:opacity-50"
          >
            {submitting ? "Saving…" : "Save draft"}
          </button>
        </form>
      ) : (
        <div className="rounded-lg border p-4 space-y-4">
          <p className="text-sm">{message}</p>
          <button
            type="button"
            disabled={!lencoReady || paying}
            onClick={() => void startPayment(createdJobId)}
            className="rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium disabled:opacity-50"
          >
            {paying ? "Opening payment…" : "Pay K500 & publish"}
          </button>
        </div>
      )}

      {message && !createdJobId ? <p className="text-sm">{message}</p> : null}
    </div>
  );
}
