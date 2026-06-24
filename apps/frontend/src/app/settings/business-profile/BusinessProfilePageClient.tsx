"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";
import {
  businessProfileApi,
  type BusinessProfile,
  ZAMBIAN_PROVINCES,
  COMMON_INDUSTRY_TAGS,
} from "@/lib/business-profile-api";
import { authPath } from "@/lib/auth-paths";

/**
 * Business profile setup / edit form.
 *
 * Fixes a Phase 2 gap: TendersMatchesPageClient links to /settings/business-profile
 * but the page didn't exist (404). Backend /business-profile CRUD shipped in PR N1.
 *
 * Behaviour:
 *   - GET on mount. 404 → empty form (new profile). 200 → pre-filled (edit).
 *   - PUT on submit. Backend requires all base fields on first create; partial after.
 *   - Successful save → redirect to /tenders/matches so the user immediately sees
 *     the AI-matched tenders that the form enables.
 */
export default function BusinessProfilePageClient() {
  const router = useRouter();
  const { token, isAuthenticated, isLoading: authLoading } = useAuth();

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [hasExisting, setHasExisting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  // Form state — mirrors BusinessProfileBase
  const [companyName, setCompanyName] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [industryTags, setIndustryTags] = useState<string[]>([]);
  const [operatingProvinces, setOperatingProvinces] = useState<string[]>([]);
  const [companyBio, setCompanyBio] = useState("");

  useEffect(() => {
    if (authLoading) return;
    if (!isAuthenticated || !token) {
      router.push(authPath("/settings/business-profile"));
      return;
    }

    (async () => {
      setLoading(true);
      setError(null);
      try {
        const profile = await businessProfileApi.get(token);
        if (profile) {
          hydrate(profile);
          setHasExisting(true);
        }
      } catch (err) {
        const msg =
          err instanceof ApiError
            ? err.detail
            : (err as Error).message ?? "Could not load your business profile.";
        setError(msg);
      } finally {
        setLoading(false);
      }
    })();
  }, [token, isAuthenticated, authLoading, router]);

  function hydrate(profile: BusinessProfile) {
    setCompanyName(profile.company_name ?? "");
    setPhoneNumber(profile.phone_number ?? "");
    setIndustryTags(profile.industry_tags ?? []);
    setOperatingProvinces(profile.operating_provinces ?? []);
    setCompanyBio(profile.company_bio ?? "");
  }

  function toggleProvince(p: string) {
    setOperatingProvinces((prev) =>
      prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p],
    );
  }

  function toggleIndustry(tag: string) {
    setIndustryTags((prev) =>
      prev.includes(tag) ? prev.filter((x) => x !== tag) : [...prev, tag],
    );
  }

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSuccessMessage(null);

    // Inline validation — matches backend Pydantic constraints so we can give
    // a clear message before the request goes out.
    if (companyName.trim().length < 2) {
      setError("Company name must be at least 2 characters.");
      return;
    }
    if (phoneNumber.trim().length < 10) {
      setError("Phone number must be at least 10 digits (use +260… format).");
      return;
    }
    if (operatingProvinces.length === 0) {
      setError("Pick at least one operating province.");
      return;
    }
    if (industryTags.length === 0) {
      setError("Pick at least one industry tag.");
      return;
    }
    if (companyBio.length > 2000) {
      setError("Company bio must be 2000 characters or fewer.");
      return;
    }
    if (!token) {
      setError("You are no longer signed in. Refresh the page and try again.");
      return;
    }

    setSaving(true);
    try {
      await businessProfileApi.upsert(token, {
        company_name: companyName.trim(),
        phone_number: phoneNumber.trim(),
        industry_tags: industryTags,
        operating_provinces: operatingProvinces,
        company_bio: companyBio.trim() || null,
      });
      setHasExisting(true);
      setSuccessMessage("Business profile saved.");
      // Send them to the matches page — the whole reason they're here.
      setTimeout(() => router.push("/tenders/matches"), 600);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.detail
          : (err as Error).message ?? "Could not save your business profile.";
      setError(msg);
    } finally {
      setSaving(false);
    }
  }

  if (loading || authLoading) {
    return (
      <div className="container mx-auto max-w-3xl py-12 px-4">
        <div className="flex items-center gap-3 text-sm text-muted-foreground">
          <span
            className="inline-block h-4 w-4 animate-spin rounded-full border-b-2"
            style={{ borderColor: "var(--primary)" }}
          />
          Loading your business profile…
        </div>
      </div>
    );
  }

  return (
    <div className="container mx-auto max-w-3xl py-8 px-4">
      <header className="mb-6">
        <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground mb-1">
          Settings
        </p>
        <h1 className="text-3xl font-bold tracking-tight mb-2">
          {hasExisting ? "Edit business profile" : "Set up your business profile"}
        </h1>
        <p className="text-sm text-muted-foreground">
          Tell us about your business so we can match you with relevant tender
          opportunities across Zambia. You can update this any time.
        </p>
      </header>

      {error && (
        <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-900 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-200">
          {error}
        </div>
      )}

      {successMessage && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900 dark:bg-emerald-950/40 dark:border-emerald-900 dark:text-emerald-200">
          {successMessage}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6">
        {/* Company name */}
        <div className="rounded-xl border bg-card p-4">
          <label htmlFor="company_name" className="block text-sm font-medium mb-2">
            Registered business name <span className="text-rose-500">*</span>
          </label>
          <input
            id="company_name"
            type="text"
            required
            minLength={2}
            maxLength={200}
            value={companyName}
            onChange={(e) => setCompanyName(e.target.value)}
            placeholder="e.g. Mwale Solutions Limited"
            className="w-full h-10 rounded-md border border-input bg-background px-3 text-sm"
          />
        </div>

        {/* Phone */}
        <div className="rounded-xl border bg-card p-4">
          <label htmlFor="phone_number" className="block text-sm font-medium mb-2">
            Business phone number <span className="text-rose-500">*</span>
          </label>
          <input
            id="phone_number"
            type="tel"
            required
            minLength={10}
            maxLength={20}
            value={phoneNumber}
            onChange={(e) => setPhoneNumber(e.target.value)}
            placeholder="+260 97 123 4567"
            className="w-full h-10 rounded-md border border-input bg-background px-3 text-sm"
          />
          <p className="mt-1 text-xs text-muted-foreground">
            Used for tender-match WhatsApp alerts when you opt in.
          </p>
        </div>

        {/* Operating provinces */}
        <div className="rounded-xl border bg-card p-4">
          <p className="block text-sm font-medium mb-2">
            Operating provinces <span className="text-rose-500">*</span>
          </p>
          <p className="text-xs text-muted-foreground mb-3">
            Pick the provinces your business can deliver in. We match you only
            against tenders that overlap your footprint.
          </p>
          <div className="flex flex-wrap gap-2">
            {ZAMBIAN_PROVINCES.map((p) => {
              const active = operatingProvinces.includes(p);
              return (
                <button
                  type="button"
                  key={p}
                  onClick={() => toggleProvince(p)}
                  aria-pressed={active}
                  className={
                    "h-8 px-3 rounded-full border text-xs font-medium transition " +
                    (active
                      ? "bg-primary text-primary-foreground border-primary"
                      : "bg-background hover:bg-muted")
                  }
                >
                  {p}
                </button>
              );
            })}
          </div>
        </div>

        {/* Industry tags */}
        <div className="rounded-xl border bg-card p-4">
          <p className="block text-sm font-medium mb-2">
            Industries / sectors you serve <span className="text-rose-500">*</span>
          </p>
          <p className="text-xs text-muted-foreground mb-3">
            Pick all that apply. Up to 20.
          </p>
          <div className="flex flex-wrap gap-2">
            {COMMON_INDUSTRY_TAGS.map((tag) => {
              const active = industryTags.includes(tag);
              return (
                <button
                  type="button"
                  key={tag}
                  onClick={() => toggleIndustry(tag)}
                  aria-pressed={active}
                  className={
                    "h-8 px-3 rounded-full border text-xs font-medium transition " +
                    (active
                      ? "bg-primary text-primary-foreground border-primary"
                      : "bg-background hover:bg-muted")
                  }
                >
                  {tag}
                </button>
              );
            })}
          </div>
        </div>

        {/* Bio */}
        <div className="rounded-xl border bg-card p-4">
          <label htmlFor="company_bio" className="block text-sm font-medium mb-2">
            What does your business do? <span className="text-muted-foreground font-normal">(optional but recommended)</span>
          </label>
          <p className="text-xs text-muted-foreground mb-3">
            A clear description sharpens the AI matching. Include capabilities,
            years of experience, key clients, and any certifications (ZPPA, ZRA TPIN,
            EIZ registration, ISO, etc.).
          </p>
          <textarea
            id="company_bio"
            rows={6}
            maxLength={2000}
            value={companyBio}
            onChange={(e) => setCompanyBio(e.target.value)}
            placeholder="e.g. Mwale Solutions Limited is a Lusaka-based ICT firm specialising in network infrastructure for government and parastatal clients. 8 years of experience, ZPPA-registered, ISO 9001 certified…"
            className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm leading-relaxed resize-y"
          />
          <p className="mt-1 text-xs text-muted-foreground text-right">
            {companyBio.length} / 2000
          </p>
        </div>

        {/* Actions */}
        <div className="flex items-center justify-between gap-3 pt-2">
          <Link
            href="/tenders/matches"
            className="text-sm underline text-muted-foreground hover:text-foreground"
          >
            ← Back to tender matches
          </Link>
          <button
            type="submit"
            disabled={saving}
            className="h-10 px-4 rounded-md bg-primary text-primary-foreground text-sm font-semibold disabled:opacity-60"
          >
            {saving
              ? "Saving…"
              : hasExisting
                ? "Save changes"
                : "Save and find matches"}
          </button>
        </div>
      </form>
    </div>
  );
}
