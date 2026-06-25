"use client";

import { useState } from "react";
import Link from "next/link";
import { authPath } from "@/lib/auth-paths";
import { btnClass } from "@/lib/cn-ui";

interface SeoLeadCaptureProps {
  hubTitle: string;
}

const INDUSTRIES = [
  "Accounting",
  "Banking",
  "Engineering",
  "Healthcare",
  "ICT",
  "Mining",
  "NGO",
  "Government",
] as const;

const LOCATIONS = [
  "Lusaka",
  "Kitwe",
  "Ndola",
  "Livingstone",
  "Remote",
] as const;

/** Primary conversion block for SEO landing pages. */
export function SeoLeadCapture({ hubTitle }: SeoLeadCaptureProps) {
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [industry, setIndustry] = useState("");
  const [location, setLocation] = useState("");

  const signupHref = authPath("/profile");
  const signupWithContact =
    phone.trim() || email.trim()
      ? `/auth?next=${encodeURIComponent("/profile")}${
          phone.trim() ? `&phone=${encodeURIComponent(phone.trim())}` : ""
        }${email.trim() ? `&email=${encodeURIComponent(email.trim())}` : ""}`
      : signupHref;

  return (
    <section
      className="mx-auto max-w-6xl px-4 py-8"
      aria-label="Get job alerts"
    >
      <div
        className="rounded-2xl border p-6 md:p-8"
        style={{
          borderColor: "var(--line)",
          background: "var(--surface)",
        }}
      >
        <div className="max-w-2xl">
          <p className="eyebrow m-0" style={{ color: "var(--green-700)" }}>
            WhatsApp job alerts
          </p>
          <h2 className="mt-2 text-xl font-semibold tracking-tight">
            Get {hubTitle.toLowerCase()} matched to your CV
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Create a free account and receive AI-scored matches on WhatsApp — no spam, unsubscribe anytime.
          </p>
        </div>

        <form
          className="mt-6 grid gap-4 md:grid-cols-2"
          onSubmit={(event) => event.preventDefault()}
        >
          <label className="block text-sm">
            <span className="mb-1 block font-medium">Phone (+260)</span>
            <input
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              placeholder="+26097XXXXXXX"
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block font-medium">Email (optional)</span>
            <input
              type="email"
              autoComplete="email"
              placeholder="you@example.com"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
            />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block font-medium">Preferred industry</span>
            <select
              value={industry}
              onChange={(event) => setIndustry(event.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
            >
              <option value="">Any industry</option>
              {INDUSTRIES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            <span className="mb-1 block font-medium">Preferred location</span>
            <select
              value={location}
              onChange={(event) => setLocation(event.target.value)}
              className="w-full rounded-lg border px-3 py-2 text-sm"
              style={{ borderColor: "var(--line)", background: "var(--bg)" }}
            >
              <option value="">Any location</option>
              {LOCATIONS.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </select>
          </label>
        </form>

        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:flex-wrap">
          <Link href={signupWithContact} className={btnClass("primary")}>
            Receive matching jobs via WhatsApp
          </Link>
          <Link href={signupWithContact} className={btnClass("secondary")}>
            Create free account
          </Link>
          <Link href="/pricing" className={btnClass("secondary")}>
            Subscribe to weekly digest
          </Link>
        </div>
      </div>
    </section>
  );
}
