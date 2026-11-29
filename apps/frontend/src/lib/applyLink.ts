/** Apply button targets + analytics source for match/job cards (Track 4e). */

export type ApplyClickSource =
  | "direct"
  | "source_fallback"
  | "enriched"
  | "description_email"
  | "listing_page";

export interface ApplyJobFields {
  title: string;
  company?: string | null;
  apply_url?: string | null;
  apply_email?: string | null;
  contact_phone?: string | null;
  source_url?: string | null;
  apply_source?: string | null;
}

export interface ApplyAction {
  href: string;
  label: string;
  applySource: ApplyClickSource;
  external: boolean;
  secondary?: ApplyAction;
}

export type ApplyContactKind = "email" | "whatsapp" | "phone" | "website";

export interface ApplyContactMethod {
  kind: ApplyContactKind;
  label: string;
  display: string;
  copyValue: string;
  href?: string;
  applySource: ApplyClickSource;
}

const SUPPORT_MAIL =
  "mailto:support@zedapply.com?subject=Help%20applying%20to%20a%20job";

/** Known Zambian job-board hosts — never treat as direct employer apply links. */
const AGGREGATOR_HOSTS = new Set([
  "jobwebzambia.com",
  "gozambiajobs.com",
  "jobsearchzambia.com",
  "jobsearchzm.com",
  "careersinafrica.com",
  "everjobs.com.zm",
]);

/**
 * Boards where applying happens on the listing page itself (LinkedIn "Easy
 * Apply", GoZambiaJobs "Apply for this job"). Mirrors
 * apps/backend/app/services/listing_page_apply.py.
 */
const LISTING_PAGE_APPLY_HOSTS: Record<string, { label: string; path: RegExp }> = {
  "linkedin.com": { label: "LinkedIn", path: /^\/(?:comm\/)?jobs\/view\//i },
  "gozambiajobs.com": { label: "GoZambiaJobs", path: /^\/jobs\/\d+/i },
};

/** Ad / sister-site links boards stamp on every listing — never an apply route. */
const PROMO_HOST_FRAGMENTS = ["onelink.me", "airtelmoney.co.zm", "ourwords.africa"];
const SISTER_BOARD_HOST_RE = /(^|\.)go(?!zambia)[a-z]+jobs\.com$/i;

function hostnameFromUrl(url: string): string | null {
  try {
    const host = new URL(url).hostname.toLowerCase();
    return host.startsWith("www.") ? host.slice(4) : host;
  } catch {
    return null;
  }
}

/** True when apply_url points at a job-board aggregator, not the employer. */
export function isAggregatorApplyUrl(url: string | null | undefined): boolean {
  if (!url?.trim()) return false;
  const host = hostnameFromUrl(url.trim());
  if (!host) return false;
  if (AGGREGATOR_HOSTS.has(host)) return true;
  return [...AGGREGATOR_HOSTS].some(
    (domain) => host === domain || host.endsWith(`.${domain}`),
  );
}

/** True for ad/sister-site URLs that must not be offered as an apply link. */
export function isPromoApplyUrl(url: string | null | undefined): boolean {
  if (!url?.trim()) return false;
  const host = hostnameFromUrl(url.trim());
  if (!host) return false;
  return (
    PROMO_HOST_FRAGMENTS.some((frag) => host.includes(frag)) ||
    SISTER_BOARD_HOST_RE.test(host)
  );
}

/** Board label ("LinkedIn" / "GoZambiaJobs") when url is a per-job listing page. */
export function listingPageSite(url: string | null | undefined): string | null {
  const raw = url?.trim();
  if (!raw || !/^https?:\/\//i.test(raw)) return null;
  const host = hostnameFromUrl(raw);
  if (!host) return null;
  let path = "";
  try {
    path = new URL(raw).pathname;
  } catch {
    return null;
  }
  for (const [suffix, cfg] of Object.entries(LISTING_PAGE_APPLY_HOSTS)) {
    if (host === suffix || host.endsWith(`.${suffix}`)) {
      return cfg.path.test(path) ? cfg.label : null;
    }
  }
  return null;
}

/** Plain-text intro users can paste into an email client (Apply modal). */
export function buildEmailIntroduction(job: ApplyJobFields): string {
  return `Dear hiring manager,

I am writing to apply for the ${job.title} role${
    job.company ? ` at ${job.company}` : ""
  }.

I found this opportunity on ZedApply and would welcome the chance to discuss my application.

Kind regards`;
}

export function buildEmailSubject(job: ApplyJobFields): string {
  return `Application: ${job.title}`;
}

function applySourceFromField(
  job: ApplyJobFields,
  field: "url" | "email",
): ApplyClickSource {
  if (job.apply_source === "description_email" || job.apply_source === "description_url") {
    return "description_email";
  }
  if (job.apply_source === "enriched") return "enriched";
  if (job.apply_source === "listing_page") return "listing_page";
  return field === "url" ? "direct" : "direct";
}

function normalizePhone(raw: string): string | null {
  const digits = raw.replace(/\D/g, "");
  if (digits.startsWith("260") && digits.length === 12) return `+${digits}`;
  if (digits.length === 10 && digits.startsWith("0")) return `+260${digits.slice(1)}`;
  if (digits.length === 9) return `+260${digits}`;
  return null;
}

function employerApplyUrl(job: ApplyJobFields): string | null {
  const url = job.apply_url?.trim();
  if (!url || !/^https?:\/\//i.test(url)) return null;
  if (isAggregatorApplyUrl(url) || isPromoApplyUrl(url)) return null;
  // LinkedIn / GoZambiaJobs listing pages are handled by listingPageApply().
  if (listingPageSite(url)) return null;
  return url;
}

export interface ListingPageApply {
  url: string;
  site: string;
}

/**
 * Apply-on-the-listing-page affordance. Used when the job has no employer URL,
 * email or phone: apply_url saved as 'listing_page' (or a LinkedIn listing
 * URL), else the job's own source_url on a listing-page board.
 */
export function listingPageApply(job: ApplyJobFields): ListingPageApply | null {
  if (job.apply_email?.trim()) return null;
  if (job.contact_phone && normalizePhone(job.contact_phone)) return null;
  for (const candidate of [job.apply_url, job.source_url]) {
    const url = candidate?.trim();
    if (!url) continue;
    const site = listingPageSite(url);
    if (site) return { url, site };
  }
  return null;
}

/** Resolve primary apply affordance for compact job cards. */
export function resolveApplyAction(job: ApplyJobFields): ApplyAction | null {
  const url = employerApplyUrl(job);
  const hasEmail = Boolean(job.apply_email?.trim());
  const phone = job.contact_phone ? normalizePhone(job.contact_phone) : null;

  if (url) {
    return {
      href: url,
      label: "Apply on company site",
      applySource: applySourceFromField(job, "url"),
      external: true,
    };
  }

  if (hasEmail) {
    return {
      href: "#",
      label: "Apply",
      applySource: applySourceFromField(job, "email"),
      external: false,
    };
  }

  if (phone) {
    return {
      href: "#",
      label: "Apply",
      applySource: "direct",
      external: false,
    };
  }

  const listing = listingPageApply(job);
  if (listing) {
    return {
      href: listing.url,
      label: `Apply on ${listing.site}`,
      applySource: "listing_page",
      external: true,
    };
  }

  return null;
}

/** Alias used in Phase 3 specs — same as {@link resolveApplyAction}. */
export const resolveApplyUrl = resolveApplyAction;

/** Legacy fallback when no structured contact exists (admin-only / stale clients). */
export function resolveApplyActionOrSupport(job: ApplyJobFields): ApplyAction {
  return (
    resolveApplyAction(job) ?? {
      href: SUPPORT_MAIL,
      label: "Contact Support",
      applySource: "source_fallback",
      external: false,
    }
  );
}

/** All structured apply channels for job detail + Apply modal. */
export function resolveApplyContactMethods(job: ApplyJobFields): ApplyContactMethod[] {
  const methods: ApplyContactMethod[] = [];
  const seen = new Set<string>();

  const push = (method: ApplyContactMethod) => {
    const key = `${method.kind}:${method.copyValue.toLowerCase()}`;
    if (seen.has(key)) return;
    seen.add(key);
    methods.push(method);
  };

  const url = employerApplyUrl(job);
  if (url) {
    push({
      kind: "website",
      label: "Web application portal",
      display: url.replace(/^https?:\/\//i, "").replace(/\/$/, ""),
      copyValue: url,
      href: url,
      applySource: applySourceFromField(job, "url"),
    });
  }

  const email = job.apply_email?.trim();
  if (email) {
    push({
      kind: "email",
      label: "Advertising email",
      display: email,
      copyValue: email,
      applySource: applySourceFromField(job, "email"),
    });
  }

  const phone = job.contact_phone ? normalizePhone(job.contact_phone) : null;
  if (phone) {
    const waDigits = phone.replace(/\D/g, "");
    push({
      kind: "phone",
      label: "Phone contact",
      display: phone,
      copyValue: phone,
      applySource: "direct",
    });
    push({
      kind: "whatsapp",
      label: "WhatsApp",
      display: phone,
      copyValue: phone,
      href: `https://wa.me/${waDigits}`,
      applySource: "direct",
    });
  }

  const listing = url ? null : listingPageApply(job);
  if (listing) {
    push({
      kind: "website",
      label: `Apply on ${listing.site}`,
      display: listing.url.replace(/^https?:\/\//i, "").replace(/\/$/, ""),
      copyValue: listing.url,
      href: listing.url,
      applySource: "listing_page",
    });
  }

  return methods;
}

/** True when the job has at least one listable apply channel in structured fields. */
export function hasStructuredApplyContact(job: ApplyJobFields): boolean {
  return resolveApplyContactMethods(job).length > 0;
}

/** True when apply should open in a new tab (employer site), not the copy modal. */
export function isExternalApplyHref(href: string | undefined | null): boolean {
  return Boolean(href && /^https?:\/\//i.test(href));
}
