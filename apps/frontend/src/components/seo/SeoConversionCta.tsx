"use client";

import Link from "next/link";
import { AUTH_GET_STARTED } from "@/lib/auth-paths";
import { btnClass } from "@/lib/cn-ui";

interface SeoConversionCtaProps {
  headline?: string;
  subtext?: string;
}

/** Primary conversion block for SEO landing pages. */
export function SeoConversionCta({
  headline = "Get matched jobs on WhatsApp",
  subtext = "Upload your CV once. ZedApply sends AI-scored matches to your phone — free to start.",
}: SeoConversionCtaProps) {
  return (
    <section
      className="mx-auto max-w-6xl px-4 py-8"
      aria-label="Sign up for job alerts"
    >
      <div
        className="rounded-2xl border p-6 md:p-8"
        style={{
          borderColor: "var(--line)",
          background: "var(--surface-2, var(--bg))",
        }}
      >
        <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
          <div className="max-w-xl">
            <p className="eyebrow m-0" style={{ color: "var(--green-600)" }}>
              Free · WhatsApp alerts
            </p>
            <h2 className="mt-2 text-xl font-semibold tracking-tight">{headline}</h2>
            <p className="mt-2 text-sm" style={{ color: "var(--muted)" }}>
              {subtext}
            </p>
          </div>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <Link href={AUTH_GET_STARTED} className={btnClass("primary")}>
              Get WhatsApp alerts
            </Link>
            <Link
              href="/auth?channel=email"
              className={btnClass("secondary")}
            >
              Sign up with email
            </Link>
          </div>
        </div>
        <p className="mt-4 text-xs" style={{ color: "var(--muted-2)" }}>
          Already have an account?{" "}
          <Link href="/auth" className="underline">
            Sign in
          </Link>{" "}
          ·{" "}
          <Link href="/pricing" className="underline">
            View plans
          </Link>
        </p>
      </div>
    </section>
  );
}
