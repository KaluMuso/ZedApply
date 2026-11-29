/**
 * API client for ZedApply backend.
 * All requests go through this client for consistent auth + error handling.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

/** Trusted-device token from POST /auth/otp/verify (remember_device). */
export const DEVICE_TOKEN_KEY = "zedapply_device_token";

function getDeviceToken(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem(DEVICE_TOKEN_KEY) || "";
}

function authHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = { ...extra };
  const device = getDeviceToken();
  if (device) {
    headers["X-Device-Token"] = device;
  }
  return headers;
}

/** JSON object bodies are stringified in apiFetch (analytics, admin bulk ops, etc.). */
type ApiJsonBody = Record<string, unknown>;

interface FetchOptions extends Omit<RequestInit, "body"> {
  token?: string;
  body?: BodyInit | null | ApiJsonBody;
}

function prepareRequestBody(
  body: FetchOptions["body"]
): BodyInit | null | undefined {
  if (body == null || typeof body !== "object") {
    return body ?? undefined;
  }
  if (
    body instanceof Blob ||
    body instanceof FormData ||
    body instanceof URLSearchParams ||
    ArrayBuffer.isView(body)
  ) {
    return body;
  }
  return JSON.stringify(body);
}

export class ApiError extends Error {
  status: number;
  detail: string;
  /** Machine-readable RFC 7807 detail when the API returns a problem code. */
  code?: string;
  /** Structured problem payload when the API returns an object detail (e.g. CV upload). */
  problem?: Record<string, unknown>;
  constructor(
    status: number,
    detail: string,
    code?: string,
    problem?: Record<string, unknown>
  ) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.code = code;
    this.problem = problem;
  }
}

const MACHINE_CODE_RE = /^[a-z][a-z0-9_]*$/;

/** Shown when fetch fails (browser "Failed to fetch") or the API returns 502/503/504. */
export const API_UNAVAILABLE_MESSAGE =
  "Our servers are temporarily unavailable. Please try again in a few minutes.";

/** Proxy/upstream failures only — not app 503s (OTP delivery, etc.). */
const GATEWAY_STATUSES = new Set([502, 504]);

function reportApi5xxToSentry(
  status: number,
  path: string,
  problem: Record<string, unknown>
): void {
  if (status < 500 || typeof window === "undefined") return;
  void import("@sentry/nextjs").then((Sentry) => {
    Sentry.captureMessage(`API ${status} ${path}`, {
      level: "error",
      extra: { problem },
      tags: {
        api_path: path,
        problem_code:
          typeof problem.detail === "string" ? problem.detail : "unknown",
      },
    });
  });
}

function parseProblemBody(
  body: Record<string, unknown>,
  fallbackStatusText: string
): { message: string; code?: string } {
  const rawDetail = body.detail;
  const detailStr =
    typeof rawDetail === "string" ? rawDetail : fallbackStatusText;
  const userMessage =
    typeof body.user_message === "string" ? body.user_message : undefined;
  const code = MACHINE_CODE_RE.test(detailStr) ? detailStr : undefined;
  const message =
    userMessage ||
    (code ? "Delivery is temporarily unavailable. Please try again." : detailStr) ||
    fallbackStatusText;
  return { message, code };
}

let _refreshPromise: Promise<AuthTokens> | null = null;

/** Default ceiling for a single API call. Without it a hung backend leaves pages on skeletons forever. */
const API_DEFAULT_TIMEOUT_MS = 90_000;

/** fetch() with a timeout, unless the caller supplied its own AbortSignal. */
function fetchWithTimeout(url: string, init: RequestInit): Promise<Response> {
  if (init.signal || typeof AbortController === "undefined") return fetch(url, init);
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), API_DEFAULT_TIMEOUT_MS);
  return fetch(url, { ...init, signal: ctrl.signal }).finally(() => clearTimeout(timer));
}

// ── GET de-duplication ──
// Several components (Navbar, MobileTabBar, per-card tier gates, page bodies)
// each fetch /profile and /subscription on mount. Identical concurrent GETs
// share one network request, and the two "who am I" endpoints are also kept
// for a few seconds so back-to-back mounts don't refetch. Any write clears it.
const inflightGets = new Map<string, Promise<unknown>>();
const recentGets = new Map<string, { at: number; value: unknown }>();
const SHORT_CACHE_TTL_MS = 5_000;
const SHORT_CACHE_PATHS = new Set(["/profile", "/subscription"]);

/** Drop all de-dupe state (called after writes, on logout, and in tests). */
export function clearApiCache(): void {
  inflightGets.clear();
  recentGets.clear();
}

function cloneValue<T>(v: T): T {
  if (v !== null && typeof v === "object" && typeof structuredClone === "function") {
    try {
      return structuredClone(v);
    } catch {
      return v;
    }
  }
  return v;
}

export async function apiFetch<T>(
  path: string,
  options: FetchOptions = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  if (method !== "GET") {
    clearApiCache();
    return apiFetchUncached<T>(path, options);
  }
  // Callers with their own AbortSignal opt out (cancellation must stay per-caller).
  if (options.signal) return apiFetchUncached<T>(path, options);

  const key = `${options.token ?? ""}|${path}`;
  const now = Date.now();
  const recent = recentGets.get(key);
  if (recent && now - recent.at < SHORT_CACHE_TTL_MS) {
    return cloneValue(recent.value as T);
  }
  let pending = inflightGets.get(key) as Promise<T> | undefined;
  if (!pending) {
    pending = apiFetchUncached<T>(path, options)
      .then((value) => {
        if (SHORT_CACHE_PATHS.has(path.split("?")[0])) {
          recentGets.set(key, { at: Date.now(), value });
        }
        return value;
      })
      .finally(() => {
        inflightGets.delete(key);
      });
    inflightGets.set(key, pending);
  }
  return pending.then(cloneValue);
}

async function apiFetchUncached<T>(
  path: string,
  options: FetchOptions = {}
): Promise<T> {
  const { token, body, ...fetchOptions } = options;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetchWithTimeout(`${API_BASE}${path}`, {
      ...fetchOptions,
      headers,
      body: prepareRequestBody(body),
    });
  } catch (err) {
    if (err instanceof TypeError || (err instanceof DOMException && err.name === "AbortError" && !fetchOptions.signal)) {
      reportApi5xxToSentry(0, path, {
        detail: "network_error",
        message: err.message,
      });
      throw new ApiError(0, API_UNAVAILABLE_MESSAGE, "api_unreachable");
    }
    throw err;
  }

  if (!res.ok) {
    if (res.status === 401 && token) {
      const refreshToken = typeof window !== "undefined" ? localStorage.getItem("zed_cv_refresh_token") : null;
      if (refreshToken) {
        try {
          if (!_refreshPromise) {
            _refreshPromise = auth.refreshTokens(refreshToken).finally(() => {
              _refreshPromise = null;
            });
          }
          const newTokens = await _refreshPromise;
          
          if (typeof window !== "undefined") {
            localStorage.setItem("zed_cv_token", newTokens.access_token);
            if (newTokens.refresh_token) {
               localStorage.setItem("zed_cv_refresh_token", newTokens.refresh_token);
            }
          }
          headers["Authorization"] = `Bearer ${newTokens.access_token}`;
          res = await fetchWithTimeout(`${API_BASE}${path}`, {
            ...fetchOptions,
            headers,
            body: prepareRequestBody(body),
          });
          
          if (res.ok) {
            if (res.status === 204) return undefined as T;
            return res.json() as Promise<T>;
          }
        } catch (refreshErr) {
          if (typeof window !== "undefined") {
            localStorage.removeItem("zed_cv_token");
            localStorage.removeItem("zed_cv_refresh_token");
            localStorage.removeItem("zed_cv_user_id");
            window.location.href = "/auth";
          }
        }
      }
    }

    const errorBody = (await res.json().catch(() => ({
      detail: res.statusText,
    }))) as Record<string, unknown>;
    const { message, code } = parseProblemBody(errorBody, res.statusText);
    reportApi5xxToSentry(res.status, path, errorBody);
    if (GATEWAY_STATUSES.has(res.status)) {
      throw new ApiError(res.status, API_UNAVAILABLE_MESSAGE, "api_unreachable");
    }
    throw new ApiError(res.status, message, code);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return res.json() as Promise<T>;
}

/** Helper to get stored auth token */
function getToken(): string {
  if (typeof window === "undefined") return "";
  return localStorage.getItem("zed_cv_token") || "";
}

// ── Auth ──
export interface OTPResponse {
  message: string;
  tier?: string | null;
  default_channel?: "email" | "whatsapp" | "both" | null;
  /** Channels the code actually went to (may differ from the one requested). */
  delivered_channels?: Array<"email" | "whatsapp"> | null;
  /** Masked destinations, e.g. { email: "p*****a@gmail.com" }. */
  destinations?: Partial<Record<"email" | "whatsapp", string>> | null;
  fallback_used?: boolean;
}

export interface AuthTokens {
  access_token: string;
  refresh_token: string;
  user_id: string;
  device_token?: string | null;
  trusted_device_login?: boolean;
  newly_created?: boolean;
}

export type OtpChannel = "email" | "whatsapp";

export const auth = {
  login: (phone: string) =>
    apiFetch<AuthTokens>("/auth/login", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ phone }),
    }),
  requestOTP: (phone: string, channel?: OtpChannel, fullName?: string, email?: string) =>
    apiFetch<OTPResponse>("/auth/otp/request", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        phone,
        ...(channel ? { channel } : {}),
        ...(fullName?.trim() ? { full_name: fullName.trim() } : {}),
        ...(email?.trim() ? { email: email.trim() } : {}),
      }),
    }),
  verifyOTP: (
    phone: string,
    code: string,
    options?: {
      consentAccepted?: boolean;
      email?: string;
      rememberDevice?: boolean;
      referralRef?: string | null;
      inviteToken?: string | null;
      fullName?: string;
    }
  ) =>
    apiFetch<AuthTokens>("/auth/otp/verify", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({
        phone,
        code,
        ...(options?.consentAccepted !== undefined && {
          consent_accepted: options.consentAccepted,
        }),
        ...(options?.email && { email: options.email }),
        remember_device: options?.rememberDevice ?? false,
        ...(options?.referralRef?.trim()
          ? { referral_ref: options.referralRef.trim() }
          : {}),
        ...(options?.inviteToken?.trim()
          ? { invite_token: options.inviteToken.trim() }
          : {}),
        ...(options?.fullName?.trim() ? { full_name: options.fullName.trim() } : {}),
      }),
    }),
  refreshTokens: (refreshToken: string) =>
    apiFetch<AuthTokens>("/auth/refresh", {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ refresh_token: refreshToken }),
    }),
};

export const REFERRAL_STORAGE_KEY = "zedapply_referral_ref";
export const INVITE_STORAGE_KEY = "zedapply_institution_invite";

export function readStoredReferralRef(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const v = sessionStorage.getItem(REFERRAL_STORAGE_KEY);
    return v?.trim() || null;
  } catch {
    return null;
  }
}

export function clearStoredReferralRef(): void {
  if (typeof window === "undefined") return;
  try {
    sessionStorage.removeItem(REFERRAL_STORAGE_KEY);
  } catch {
    /* private mode */
  }
}

export function readStoredInviteToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const v = sessionStorage.getItem(INVITE_STORAGE_KEY);
    return v?.trim() || null;
  } catch {
    return null;
  }
}

export function clearStoredInviteToken(): void {
  if (typeof window === "undefined") return;
  try {
    sessionStorage.removeItem(INVITE_STORAGE_KEY);
  } catch {
    /* private mode */
  }
}

// ── CV structured sections (task #59) ──
// Mirrors apps/backend/app/schemas/cv_sections.py exactly. Keep these in
// sync — they're the canonical wire shape for cvs.parsed_data.sections.

export type LanguageProficiency = "native" | "fluent" | "conversational" | "basic";

export interface CVHeader {
  linkedin_url?: string | null;
  portfolio_url?: string | null;
  github_url?: string | null;
}

export interface ProfessionalSummary {
  text: string;
}

export interface WorkExperience {
  title: string;
  company: string;
  location?: string;
  start_date?: string;
  end_date?: string | null;
  achievements: string[];
}

export interface Education {
  degree: string;
  institution: string;
  location?: string;
  start_date?: string;
  end_date?: string | null;
  gpa?: string | null;
  thesis?: string | null;
}

export interface Certification {
  name: string;
  issuer?: string;
  year?: string | null;
  expiry?: string | null;
}

export interface CVLanguage {
  name: string;
  proficiency: LanguageProficiency;
}

export interface CVProject {
  name: string;
  role?: string;
  technologies: string[];
  outcome?: string;
}

export interface CVAchievement {
  title: string;
  year?: string | null;
}

export interface Publication {
  title: string;
  venue?: string;
  year?: string | null;
  url?: string | null;
}

export interface Membership {
  organisation: string;
  role: string;
  year_started?: string | null;
  year_ended?: string | null;
}

export interface VolunteerWork {
  organisation: string;
  role?: string;
  start_date?: string;
  end_date?: string | null;
  description?: string;
}

export interface Reference {
  name: string;
  title?: string;
  organisation?: string;
  phone?: string | null;
  email?: string | null;
}

export interface CVSections {
  header?: CVHeader | null;
  professional_summary?: ProfessionalSummary | null;
  work_experience: WorkExperience[];
  education: Education[];
  certifications: Certification[];
  languages: CVLanguage[];
  projects: CVProject[];
  achievements: CVAchievement[];
  publications: Publication[];
  memberships: Membership[];
  volunteer_work: VolunteerWork[];
  references: Reference[];
}

// ── Profile ──
export interface UserProfile {
  id: string;
  phone: string;
  full_name: string | null;
  email: string | null;
  skills: string[];
  cv_uploaded: boolean;
  subscription_tier: string;
  role?: string;
  location?: string | null;
  years_experience?: number;
  /** Structured CV body from cv_parser (task #59). Null when no CV
   *  is uploaded or when the upload pre-dates structured parsing. */
  cv_sections?: CVSections | null;
  referral_code?: string;
  referral_signups_count?: number;
  referral_qualified_count?: number;
  /** From users.education JSONB — used for profile completeness. */
  education?: Record<string, unknown>[];
  /** From users.certifications JSONB — used for profile completeness. */
  certifications?: Record<string, unknown>[];
}

// @openapi NotificationPreferences
export interface NotificationPreferences {
  whatsapp_alerts: boolean;
  email_notifications_enabled: boolean;
  language: "en" | "bem";
}

// @openapi UserPreferences
export type PreferredNotificationChannel = "email" | "whatsapp" | "both";

export interface UserPreferences {
  whatsapp_number: string | null;
  location: string | null;
  currency: "ZMW" | "USD";
  alert_frequency: "daily" | "weekly" | "muted";
  whatsapp_verified: boolean;
  preferred_notification_channel: PreferredNotificationChannel;
  whatsapp_digest_available: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  profile_visible_to_employers: boolean;
  hidden_employer_name: string | null;
  notify_product_updates: boolean;
  display_timezone: string;
}

// @openapi UserPreferencesUpdate
export interface UserPreferencesUpdate {
  whatsapp_number?: string;
  location?: string;
  currency?: "ZMW" | "USD";
  alert_frequency?: "daily" | "weekly" | "muted";
  preferred_notification_channel?: PreferredNotificationChannel;
  quiet_hours_start?: string;
  quiet_hours_end?: string;
  profile_visible_to_employers?: boolean;
  hidden_employer_name?: string | null;
  notify_product_updates?: boolean;
  display_timezone?: string;
}

export interface NotificationChannels {
  whatsapp: boolean;
  email: boolean;
}

export interface AutoMatchPreferences {
  auto_match_enabled: boolean;
  notification_channels: NotificationChannels;
}

// ── Job-search preferences (Phase 2 Initiative #4) ─────────────────
// Distinct from NotificationPreferences (/profile/preferences) and
// UserPreferences (/users/me/preferences). These are job-search prefs and back
// the rewritten Preferences tab. Both endpoints live; they cover
// orthogonal concerns.

export type PreferenceLanguageProficiency =
  | "native"
  | "fluent"
  | "intermediate"
  | "basic";

export type JobSalaryFrequency = "monthly" | "annual" | "hourly" | "daily";

export type PreferredWorkArrangement = "remote" | "hybrid" | "onsite" | "any";

export type TargetRolesSource = "user_provided" | "cv_inferred" | "mixed";

export interface PreferredLanguage {
  language: string;
  proficiency: PreferenceLanguageProficiency;
}

export interface IndustryExperience {
  industry: string;
  years_experience: number;
}

// @openapi JobPreferences
export interface JobPreferences {
  target_roles: string[];
  target_roles_source: TargetRolesSource;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string;
  salary_frequency: JobSalaryFrequency | null;
  preferred_work_arrangement: PreferredWorkArrangement | null;
  willing_to_relocate: boolean;
  acceptable_regions: string[];
  languages: PreferredLanguage[];
  industries: IndustryExperience[];
  extras: Record<string, unknown>;
  auto_populated_at: string | null;
  manually_updated_at: string | null;
  /** Per-field hint computed by the API — which fields are still
   *  showing values from the CV auto-populate path. Empty once the
   *  user has manually edited the row at all. */
  auto_populated_fields: string[];
}

// @openapi JobPreferencesUpdate
export interface JobPreferencesUpdate {
  target_roles?: string[];
  salary_min?: number | null;
  salary_max?: number | null;
  salary_currency?: string;
  salary_frequency?: JobSalaryFrequency | null;
  preferred_work_arrangement?: PreferredWorkArrangement | null;
  willing_to_relocate?: boolean;
  acceptable_regions?: string[];
  languages?: PreferredLanguage[];
  industries?: IndustryExperience[];
  extras?: Record<string, unknown>;
}

export const preferencesApi = {
  get: (token: string) => apiFetch<JobPreferences>("/preferences", { token }),
  patch: (token: string, data: JobPreferencesUpdate) =>
    apiFetch<JobPreferences>("/preferences", {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
};

export type SkillProficiency = "beginner" | "intermediate" | "advanced" | "expert";

export interface UserSkill {
  name: string;
  proficiency: SkillProficiency;
  source: "cv_parse" | "manual" | "assessment";
}

export interface UserSkillsList {
  skills: UserSkill[];
}

export const profile = {
  get: (token: string) => apiFetch<UserProfile>("/profile", { token }),
  update: (
    token: string,
    data: {
      full_name?: string | null;
      email?: string | null;
      location?: string | null;
      years_experience?: number;
    }
  ) =>
    apiFetch<UserProfile>("/profile", {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  /**
   * @deprecated Use `me.deleteAccount` (DELETE /me with `confirm_phone`).
   * Legacy DELETE /profile skips phone confirmation and storage purge.
   */
  remove: (token: string) =>
    apiFetch<{ deleted: boolean; user_id: string }>("/profile", {
      method: "DELETE",
      token,
    }),
  getPreferences: (token: string) =>
    apiFetch<NotificationPreferences>("/profile/preferences", { token }),
  updatePreferences: (token: string, data: Partial<NotificationPreferences>) =>
    apiFetch<NotificationPreferences>("/profile/preferences", {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  getSkills: (token: string) => apiFetch<UserSkillsList>("/profile/skills", { token }),
  addSkill: (token: string, data: { name: string; proficiency?: SkillProficiency }) =>
    apiFetch<UserSkillsList>("/profile/skills", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  updateSkill: (token: string, name: string, proficiency: SkillProficiency) =>
    apiFetch<UserSkillsList>(`/profile/skills/${encodeURIComponent(name)}`, {
      method: "PATCH",
      token,
      body: JSON.stringify({ proficiency }),
    }),
  removeSkill: (token: string, name: string) =>
    apiFetch<UserSkillsList>(`/profile/skills/${encodeURIComponent(name)}`, {
      method: "DELETE",
      token,
    }),
};

export const userPreferences = {
  get: (token: string) =>
    apiFetch<UserPreferences>("/users/me/preferences", { token }),
  patch: (token: string, data: UserPreferencesUpdate) =>
    apiFetch<UserPreferences>("/users/me/preferences", {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
};

export const autoMatchPreferences = {
  get: (token: string) =>
    apiFetch<AutoMatchPreferences>("/users/me/preferences/auto-match", { token }),
  patch: (token: string, data: Partial<AutoMatchPreferences>) =>
    apiFetch<AutoMatchPreferences>("/users/me/preferences/auto-match", {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
};

// ── Admin ──
export interface AdminStats {
  users_total: number;
  users_active_30d: number;
  subscriptions_active: number;
  subscriptions_paid: number;
  jobs_total: number;
  jobs_active: number;
  jobs_expired: number;
  matches_24h: number;
  matches_total: number;
  revenue_ngwee_30d: number;
  revenue_ngwee_total: number;
  pending_review_count: number;
  jobs_deactivated: number;
  jobs_need_review: number;
  jobs_active_public: number;
}

// @openapi AdminFunnelStep
export interface AdminFunnelStep {
  step: string;
  label: string;
  users: number;
  events: number;
  conversion_from_prev: number | null;
}

// @openapi AdminFunnel
export interface AdminFunnel {
  days: number;
  since: string;
  steps: AdminFunnelStep[];
}

export interface AdminReviewQueueOverview {
  need_review: number;
  deactivated: number;
  active_public: number;
  auto_dismiss_hidden_eligible: number;
  dismiss_expired_eligible: number;
  dismiss_junk_eligible: number;
  active_no_deadline_pending: number;
}

export interface AdminLlmCostByModel {
  model: string;
  cost_usd: number;
  request_count: number;
  prompt_tokens: number;
  completion_tokens: number;
}

export interface AdminLlmCostByFeature {
  feature: string;
  cost_usd: number;
  request_count: number;
}

export interface AdminLlmCostDay {
  date: string;
  cost_usd: number;
}

export interface AdminLlmCostStats {
  days: number;
  total_cost_usd: number;
  total_requests: number;
  by_model: AdminLlmCostByModel[];
  by_feature: AdminLlmCostByFeature[];
  daily: AdminLlmCostDay[];
}

export interface AdminUserRow {
  id: string;
  phone: string;
  full_name: string | null;
  location: string | null;
  subscription_tier: string;
  role: string;
  matches_used: number;
  matches_limit: number;
  welcome_match_bonus?: number | null;
  welcome_match_bonus_until?: string | null;
  created_at: string | null;
}

export interface AdminUserList {
  users: AdminUserRow[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export interface AdminJobRow {
  id: string;
  title: string;
  company: string | null;
  location: string | null;
  source: string;
  source_url?: string | null;
  apply_url?: string | null;
  quality_score: number;
  is_active: boolean;
  closing_date: string | null;
  posted_at: string | null;
}

export interface AdminJobList {
  jobs: AdminJobRow[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export interface AdminJobReviewRow {
  id: string;
  title: string;
  company: string | null;
  description?: string | null;
  source: string;
  source_url: string | null;
  location: string | null;
  apply_email: string | null;
  closing_date: string | null;
  employment_type: string | null;
  salary_text: string | null;
  reasons: string[];
  is_active: boolean;
  created_at: string | null;
}

export interface AdminJobReviewQueue {
  jobs: AdminJobReviewRow[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export interface AdminJobReviewUpdate {
  title?: string;
  company?: string;
  description?: string;
  apply_url?: string;
  apply_email?: string;
  closing_date?: string;
  application_instructions?: string;
}

export interface AdminScrapeLinkRequest {
  url: string;
}

export interface AdminScrapeLinkResponse {
  jobs_found: number;
  jobs_ingested: number;
  details: string[];
}

export interface AdminIngestUrlRequest {
  url: string;
  override_company?: string;
  override_location?: string;
}

export interface AdminIngestUrlResponse {
  job_id?: string;
  status: string;
  title?: string;
  company?: string;
  extraction_warnings: string[];
}

export interface AdminPaymentRow {
  id: string;
  user_id: string;
  user_phone: string | null;
  amount: number;
  currency: string;
  payment_method: string;
  provider: string | null;
  provider_ref?: string | null;
  invoice_number?: string | null;
  status: string;
  created_at: string | null;
  completed_at: string | null;
}

export interface AdminPaymentDetail extends AdminPaymentRow {
  user_email: string | null;
  user_full_name: string | null;
  webhook_summary: Record<string, unknown> | null;
  tier_inferred: string | null;
}

export interface AdminBillingHealth {
  lenco_environment: string;
  lenco_api_url: string;
  lenco_api_key_set: boolean;
  lenco_public_key_set: boolean;
  lenco_webhook_secret_set: boolean;
  lenco_verify_signatures: boolean;
  lenco_production_ready: boolean;
  webhook_url_expected: string;
  payments_pending: number;
  payments_failed_24h: number;
  payments_completed_24h: number;
  lenco_completed_24h: number;
  subscriptions_cancelling: number;
  checked_at: string;
}

/** One probe result inside GET /admin/automation/status `services`. */
export interface AdminServiceCheck {
  ok: boolean;
  latency_ms?: number;
  error?: string;
}

export interface AdminServicesHealth {
  n8n: AdminServiceCheck;
  waha: AdminServiceCheck;
  supabase: AdminServiceCheck;
}

/**
 * Subset of GET /admin/automation/status the Overview tab consumes.
 * The endpoint returns more (catalog, delivery stats); type only what
 * the dashboard reads so the backend can evolve the rest freely.
 */
export interface AdminAutomationStatus {
  generated_at: string;
  overall_status?: string | null;
  services?: AdminServicesHealth;
}

export interface AdminPaymentList {
  payments: AdminPaymentRow[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
  total_completed_ngwee: number;
}

export interface AdminMatchRow {
  id: string;
  user_id: string;
  user_phone: string | null;
  job_id: string;
  job_title: string;
  job_company: string | null;
  score: number;
  status: string | null;
  created_at: string | null;
}

export interface AdminMatchList {
  matches: AdminMatchRow[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export type SubscriptionTier =
  | "free"
  | "starter"
  | "professional"
  | "super_standard";

export interface AdminTierBreakdown {
  free: number;
  starter: number;
  professional: number;
  super_standard: number;
  total_active: number;
}

export interface AdminSubscriptionRow {
  user_id: string;
  user_phone: string | null;
  full_name: string | null;
  tier: SubscriptionTier;
  status: string;
  matches_used: number;
  matches_limit: number;
  current_period_end: string | null;
  cancelled_at?: string | null;
  lenco_subscription_ref?: string | null;
  created_at: string | null;
}

export interface AdminSubscriptionList {
  breakdown: AdminTierBreakdown;
  subscriptions: AdminSubscriptionRow[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export interface AdminSubscriptionMetrics {
  mrr_kwacha: number;
  mrr_ngwee: number;
  active_subscriptions: number;
  cancelled_this_month: number;
  active_at_month_start: number;
  churn_rate: number;
  month_start: string;
}

export interface AdminContactFixJobRow {
  id: string;
  title: string;
  company: string | null;
  source_url: string | null;
  apply_url: string | null;
  apply_email: string | null;
  contact_phone: string | null;
  posted_at: string | null;
}

export interface AdminContactFixJobList {
  jobs: AdminContactFixJobRow[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
  fixed_count: number;
}

export interface AdminJobContactPatch {
  apply_url?: string;
  apply_email?: string;
  contact_phone?: string;
  mark_uncontactable?: boolean;
  reason?: string;
}

export interface ScrapingSourceEntry {
  url: string;
  source_type: string;
  scraped_at: string;
}

/** POST /admin/jobs body — admin_published is PATCH-only (AdminJobUpdate). */
export interface AdminJobCreate {
  title: string;
  company?: string;
  location?: string;
  description: string;
  source: "manual" | "scraper" | "ocr" | "partner";
  employment_type?: EmploymentType;
  work_arrangement?: WorkArrangement;
  apply_url?: string;
  apply_email?: string;
  contact_phone?: string;
  closing_date?: string;
  salary_min?: number;
  salary_max?: number;
  source_url?: string;
  requirements?: string[];
  skills_required?: string[];
}

export interface AdminEmailHealth {
  status: "ok" | "degraded" | "error";
  code?: string | null;
  message: string;
  api_key_configured: boolean;
  from_email: string;
  from_domain?: string | null;
  domain_verified?: boolean | null;
  domains_listed?: number | null;
}

// @openapi AdminWhatsAppReceiptsToday
export interface AdminWhatsAppReceiptsToday {
  sent: number;
  delivered: number;
  failed: number;
  total: number;
}

// @openapi AdminWahaHealthSnapshot
export interface AdminWahaHealthSnapshot {
  session_name?: string | null;
  is_healthy: boolean;
  session_status?: string | null;
  checked_at?: string | null;
  dashboard_flag?: boolean;
  alert_sent_at?: string | null;
}

export interface AdminWhatsAppDeadLetterRow {
  id: string;
  message_type: string;
  destination: string;
  last_error: string;
  moved_at: string;
}

export interface AdminWhatsAppRetryRow {
  id: string;
  message_type: string;
  destination: string;
  attempt_count: number;
  next_attempt_at: string;
  last_error?: string | null;
}

// @openapi AdminWhatsAppDashboard
export interface AdminWhatsAppDashboard {
  sent_today: number;
  pending_count: number;
  retry_queue_count: number;
  dead_letter_count: number;
  delivery_rate_pct: number | null;
  failure_rate_pct: number | null;
  receipts_today: AdminWhatsAppReceiptsToday;
  waha_health: AdminWahaHealthSnapshot | null;
  recent_dead_letters: AdminWhatsAppDeadLetterRow[];
  recent_retry_queue: AdminWhatsAppRetryRow[];
}

// @openapi AdminWhatsAppQueueDrainResult
export interface AdminWhatsAppQueueDrainResult {
  sent: number;
  retry_scheduled: number;
  dead_letter: number;
  errors: number;
}

// @openapi AdminWhatsAppHealthCheckResult
export interface AdminWhatsAppHealthCheckResult {
  is_healthy: boolean;
  session_status?: string | null;
  reachable: boolean;
  alert_sent: boolean;
  checked_at: string;
}

export const adminWhatsApp = {
  dashboard: (token: string) =>
    apiFetch<AdminWhatsAppDashboard>("/admin/whatsapp/dashboard", { token }),
  drainQueue: (token: string, limit = 50) =>
    apiFetch<AdminWhatsAppQueueDrainResult>(
      `/admin/whatsapp/queue/drain?limit=${encodeURIComponent(String(limit))}`,
      { method: "POST", token },
    ),
  healthCheck: (token: string) =>
    apiFetch<AdminWhatsAppHealthCheckResult>("/admin/whatsapp/health/check", {
      method: "POST",
      token,
    }),
};

export interface GscHealthResponse {
  configured: boolean;
  site_url: string;
  status: "ok" | "degraded" | "error" | "not_configured";
  message: string;
  verified_sites?: string[];
  sitemaps?: Array<{
    path: string;
    submitted?: number | null;
    indexed?: number | null;
    warnings?: number | null;
    errors?: number | null;
  }>;
}

export interface IndexationOrphan {
  path: string;
  reason: string;
  impressions_28d?: number | null;
  http_status?: number | null;
}

export interface IndexationAuditResponse {
  site_url: string;
  audited_at: string;
  gsc_configured: boolean;
  sitemap_hub_count: number;
  footer_linked_count: number;
  unlinked_hub_count: number;
  impressions_total_28d?: number | null;
  clicks_total_28d?: number | null;
  pages_with_impressions?: number | null;
  orphans: IndexationOrphan[];
  sitemap_unreachable?: string[];
  errors?: string[];
}

export interface GscSnapshotResponse {
  id: string;
  captured_at: string;
  site_url: string;
  configured: boolean;
  impressions?: number | null;
  clicks?: number | null;
  orphan_count: number;
  coverage: Record<string, unknown>;
}

export interface ScrapeTarget {
  id: string;
  company_name: string;
  url: string;
  target_type?: string | null;
  cron_interval_hours: number;
  last_scraped_at?: string | null;
  is_active: boolean;
  last_status?: "ok" | "error" | null;
  last_error?: string | null;
  last_error_at?: string | null;
  last_success_at?: string | null;
  consecutive_failures?: number;
  /** Consecutive "ok" runs that found nothing (migration 199). */
  consecutive_empty_runs?: number;
  last_items_found?: number | null;
  last_new_inserted?: number | null;
  /** Yield window (days) and counts: rows this target created / of those, live (migration 199). */
  yield_window_days?: number;
  jobs_found_30d?: number;
  jobs_published_30d?: number;
}

export interface ForceScrapeStart {
  run_id: string;
  status: string;
  company_name: string;
  target_type: string;
  started_at: string;
}

export interface ForceScrapeStatus {
  run_id: string;
  target_id: string;
  target_type: string;
  status: "running" | "complete" | "failed";
  items_found: number;
  new_inserted: number;
  error?: string | null;
  started_at: string;
  finished_at?: string | null;
}

export interface ScrapeRun extends ForceScrapeStatus {
  company_name?: string | null;
}

export const admin = {
  scrapeTargets: {
    list: (token: string) =>
      apiFetch<ScrapeTarget[]>("/admin/scrape-targets/list", { token }),
    add: (data: { company_name: string; url: string; cron_interval_hours: number; target_type?: string }, token: string) =>
      apiFetch<unknown>("/admin/scrape-targets/add", {
        method: "POST",
        token,
        body: data,
      }),
    toggle: (id: string, is_active: boolean, token: string) =>
      apiFetch<unknown>("/admin/scrape-targets/toggle", {
        method: "PATCH",
        token,
        body: { id, is_active },
      }),
    delete: (id: string, token: string) =>
      apiFetch<{ success: boolean }>("/admin/scrape-targets/delete", {
        method: "DELETE",
        token,
        body: { id },
      }),
    trigger: (token: string) =>
      apiFetch<{ processed: number; results: unknown[] }>("/admin/scrape-targets/trigger", {
        method: "POST",
        token,
      }),
    force: (id: string, token: string) =>
      apiFetch<ForceScrapeStart>("/admin/scrape-targets/force", {
        method: "POST",
        token,
        body: { id },
      }),
    forceStatus: (runId: string, token: string) =>
      apiFetch<ForceScrapeStatus>(`/admin/scrape-targets/force/${runId}`, {
        token,
      }),
    runs: (token: string, limit = 20) =>
      apiFetch<{ runs: ScrapeRun[] }>(
        `/admin/scrape-targets/runs?limit=${limit}`,
        { token },
      ),
  },
  emailHealth: (token: string) =>
    apiFetch<AdminEmailHealth>("/admin/email/health", { token }),
  seo: {
    gscHealth: (token: string) =>
      apiFetch<GscHealthResponse>("/admin/seo/gsc-health", { token }),
    indexationAudit: (token: string) =>
      apiFetch<IndexationAuditResponse>("/admin/seo/indexation-audit", { token }),
    snapshots: (token: string, limit = 12) =>
      apiFetch<{ snapshots: GscSnapshotResponse[] }>(
        `/admin/seo/snapshots?limit=${limit}`,
        { token },
      ),
    captureSnapshot: (token: string) =>
      apiFetch<GscSnapshotResponse>("/admin/seo/snapshots", {
        method: "POST",
        token,
      }),
  },
  stats: (token: string) => apiFetch<AdminStats>("/admin/stats", { token }),
  funnel: (token: string, days = 14) =>
    apiFetch<AdminFunnel>(
      `/admin/funnel?days=${encodeURIComponent(String(days))}`,
      { token }
    ),
  llmCostStats: (token: string, params?: { days?: number }) => {
    const q = new URLSearchParams();
    if (params?.days) q.set("days", String(params.days));
    const qs = q.toString();
    return apiFetch<AdminLlmCostStats>(
      `/admin/llm-cost-stats${qs ? `?${qs}` : ""}`,
      { token }
    );
  },
  /** GET /admin/export/companies.csv — authenticated CSV download */
  exportCompaniesCsv: async (token: string): Promise<void> => {
    const res = await fetch(`${API_BASE}/admin/export/companies.csv`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: res.statusText }));
      throw new ApiError(res.status, body.detail || "Could not export companies");
    }
    const blob = await res.blob();
    const cd = res.headers.get("content-disposition") || "";
    const match = cd.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || "companies.csv";
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
  users: (
    token: string,
    params?: { page?: number; per_page?: number; search?: string; tier?: string }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    if (params?.search) q.set("search", params.search);
    if (params?.tier) q.set("tier", params.tier);
    return apiFetch<AdminUserList>(`/admin/users?${q}`, { token });
  },
  jobsNeedsContactFix: (
    token: string,
    params?: { page?: number; per_page?: number }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    return apiFetch<AdminContactFixJobList>(
      `/admin/jobs/needs-contact-fix?${q}`,
      { token }
    );
  },
  patchJobContact: (token: string, jobId: string, data: AdminJobContactPatch) =>
    apiFetch<Record<string, unknown>>(
      `/admin/jobs/${encodeURIComponent(jobId)}/contact`,
      { method: "PATCH", token, body: JSON.stringify(data) }
    ),
  subscriptionMetrics: (token: string) =>
    apiFetch<AdminSubscriptionMetrics>("/admin/subscriptions/metrics", { token }),
  jobs: (
    token: string,
    params?: { page?: number; per_page?: number; expired?: boolean; is_active?: boolean; missing_apply_link?: boolean }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    if (params?.expired !== undefined) q.set("expired", String(params.expired));
    if (params?.is_active !== undefined) q.set("is_active", String(params.is_active));
    if (params?.missing_apply_link !== undefined) q.set("missing_apply_link", String(params.missing_apply_link));
    return apiFetch<AdminJobList>(`/admin/jobs?${q}`, { token });
  },
  reviewQueue: (
    token: string,
    params?: { page?: number; per_page?: number }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    return apiFetch<AdminJobReviewQueue>(`/admin/jobs/review-queue?${q}`, { token });
  },
  /** Track 4e queue: is_review_required jobs, newest first */
  track4eReviewQueue: (
    token: string,
    params?: { page?: number; per_page?: number; preset?: "active_no_deadline" }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    if (params?.preset) q.set("preset", params.preset);
    return apiFetch<AdminJobReviewQueue>(`/admin/review-jobs?${q}`, { token });
  },
  updateTrack4eReviewJob: (
    token: string,
    jobId: string,
    data: AdminJobReviewUpdate
  ) =>
    apiFetch<{ id: string; is_active: boolean; is_review_required: boolean }>(
      `/admin/review-jobs/${encodeURIComponent(jobId)}`,
      { method: "PATCH", token, body: JSON.stringify(data) }
    ),
  dismissTrack4eReviewJob: (token: string, jobId: string, data: { reason: string; reason_code?: string }) =>
    apiFetch<void>(
      `/admin/review-jobs/${encodeURIComponent(jobId)}/dismiss`,
      { method: "POST", token, body: JSON.stringify(data) }
    ),
  forceDeepEnrich: (token: string, jobId: string) =>
    apiFetch<{ enriched: boolean; outcome: string; deep_enriched_at: string | null }>(
      `/admin/jobs/${encodeURIComponent(jobId)}/re-enrich`,
      { method: "POST", token, body: "{}" }
    ),
  bulkMarkReviewDuplicate: (token: string, jobIds: string[]) =>
    apiFetch<{ updated: number }>("/admin/review-jobs/bulk-mark-duplicate", {
      method: "POST",
      token,
      body: JSON.stringify({ job_ids: jobIds }),
    }),
  bulkPermanentlyInactive: (token: string, jobIds: string[]) =>
    apiFetch<{ updated: number }>("/admin/review-jobs/bulk-permanently-inactive", {
      method: "POST",
      token,
      body: JSON.stringify({ job_ids: jobIds }),
    }),
  reviewQueueOverview: (token: string) =>
    apiFetch<AdminReviewQueueOverview>("/admin/review-jobs/overview", { token }),
  bulkAutoDismissHiddenReview: (
    token: string,
    body?: { dry_run?: boolean; limit?: number }
  ) =>
    apiFetch<{ dry_run: boolean; eligible: number; dismissed: number }>(
      "/admin/review-jobs/bulk-auto-dismiss-hidden",
      {
        method: "POST",
        token,
        body: JSON.stringify(body ?? {}),
      }
    ),
  bulkDismissExpiredReview: (
    token: string,
    body?: { dry_run?: boolean; limit?: number }
  ) =>
    apiFetch<{ dry_run: boolean; eligible: number; dismissed: number; category: string }>(
      "/admin/review-jobs/bulk-dismiss-expired",
      { method: "POST", token, body: JSON.stringify(body ?? {}) }
    ),
  bulkDismissJunkReview: (
    token: string,
    body?: { dry_run?: boolean; limit?: number }
  ) =>
    apiFetch<{ dry_run: boolean; eligible: number; dismissed: number; category: string }>(
      "/admin/review-jobs/bulk-dismiss-junk",
      { method: "POST", token, body: JSON.stringify(body ?? {}) }
    ),
  bulkDismissSafeReview: (
    token: string,
    body?: { dry_run?: boolean; limit?: number }
  ) =>
    apiFetch<{
      dry_run: boolean;
      hidden_eligible: number;
      hidden_dismissed: number;
      expired_eligible: number;
      expired_dismissed: number;
      junk_eligible: number;
      junk_dismissed: number;
    }>("/admin/review-jobs/bulk-dismiss-safe", {
      method: "POST",
      token,
      body: JSON.stringify(body ?? {}),
    }),
  approveReviewJob: (token: string, jobId: string, data: AdminJobReviewUpdate) =>
    apiFetch<{ id: string; is_active: boolean; admin_reviewed_at: string }>(
      `/admin/jobs/${encodeURIComponent(jobId)}/approve`,
      { method: "POST", token, body: JSON.stringify(data) }
    ),
  dismissReviewJob: (token: string, jobId: string) =>
    apiFetch<{ id: string; is_active: boolean; admin_reviewed_at: string }>(
      `/admin/jobs/${encodeURIComponent(jobId)}/dismiss`,
      { method: "POST", token }
    ),
  bulkDeactivate: (
    token: string,
    body: { job_ids?: string[]; expired_only?: boolean }
  ) =>
    apiFetch<{ deactivated: number }>("/admin/jobs/bulk-deactivate", {
      method: "POST",
      token,
      body: JSON.stringify(body),
    }),
  payments: (
    token: string,
    params?: { page?: number; per_page?: number; status?: string; provider?: string }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    if (params?.status) q.set("status", params.status);
    if (params?.provider) q.set("provider", params.provider);
    return apiFetch<AdminPaymentList>(`/admin/payments?${q}`, { token });
  },
  paymentDetail: (token: string, paymentId: string) =>
    apiFetch<AdminPaymentDetail>(`/admin/payments/${encodeURIComponent(paymentId)}`, {
      token,
    }),
  billingHealth: (token: string) =>
    apiFetch<AdminBillingHealth>("/admin/billing/health", { token }),
  automationStatus: (token: string) =>
    apiFetch<AdminAutomationStatus>("/admin/automation/status", { token }),
  matches: (
    token: string,
    params?: { page?: number; per_page?: number; min_score?: number }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    if (params?.min_score !== undefined) q.set("min_score", String(params.min_score));
    return apiFetch<AdminMatchList>(`/admin/matches?${q}`, { token });
  },
  subscriptions: (
    token: string,
    params?: { page?: number; per_page?: number; tier?: string; status?: string }
  ) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    if (params?.tier) q.set("tier", params.tier);
    if (params?.status) q.set("status", params.status);
    return apiFetch<AdminSubscriptionList>(`/admin/subscriptions?${q}`, { token });
  },
  updateSubscription: (
    token: string,
    userId: string,
    tier: SubscriptionTier
  ) =>
    apiFetch<AdminSubscriptionRow>(
      `/admin/subscriptions/${encodeURIComponent(userId)}`,
      {
        method: "PATCH",
        token,
        body: JSON.stringify({ tier }),
      }
    ),
  updateWelcomeBonus: (
    token: string,
    userId: string,
    body: { welcome_match_bonus?: number; welcome_match_bonus_until?: string }
  ) =>
    apiFetch<AdminUserRow>(
      `/admin/users/${encodeURIComponent(userId)}/welcome-bonus`,
      {
        method: "PATCH",
        token,
        body: JSON.stringify(body),
      }
    ),
  repairDeliveryQuota: (
    token: string,
    userId: string,
    body?: { reset_month_credits?: boolean; apply_welcome?: boolean },
  ) =>
    apiFetch<{
      user_id: string;
      tier: string;
      matches_limit: number;
      credited_before: number;
      credited_after: number;
      credits_reset_this_month: number;
      newly_credited_job_ids: string[];
      welcome_bonus_updated: boolean;
    }>(`/admin/users/${encodeURIComponent(userId)}/repair-delivery-quota`, {
      method: "POST",
      token,
      body: JSON.stringify(body ?? {}),
    }),
  createJob: (token: string, data: AdminJobCreate) =>
    apiFetch<Job>("/admin/jobs", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  updateJob: (
    token: string,
    jobId: string,
    data: Partial<AdminJobCreate> & { is_active?: boolean; admin_published?: boolean }
  ) =>
    apiFetch<Job>(`/admin/jobs/${encodeURIComponent(jobId)}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  deleteJob: (token: string, jobId: string) =>
    apiFetch<{ deleted: boolean; id: string }>(
      `/admin/jobs/${encodeURIComponent(jobId)}`,
      { method: "DELETE", token }
    ),
  reEnrichJob: (token: string, jobId: string) =>
    apiFetch<{ enriched: boolean; deep_enriched_at: string | null; admin_published: boolean | null; description_length: number | null }>(
      `/admin/jobs/${encodeURIComponent(jobId)}/re-enrich`,
      { method: "POST", token, body: "{}" }
    ),
  scrapeLink: (token: string, data: AdminScrapeLinkRequest) =>
    apiFetch<AdminScrapeLinkResponse>("/admin/scrape-link", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  ingestUrl: (token: string, data: AdminIngestUrlRequest) =>
    apiFetch<AdminIngestUrlResponse>("/admin/jobs/ingest-url", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
};

/** How a skill-review suggestion was computed (pg_trgm RPC vs embedding fallback). */
export type SkillReviewMethod = "trgm" | "embedding";

export interface SkillReviewSuggestion {
  candidate_id: string;
  candidate_name: string;
  suggested_id: string;
  suggested_name: string;
  /** 0..1 similarity between candidate and suggested canonical. */
  similarity: number;
  /** job_skills + user_skills rows referencing the candidate. */
  occurrences: number;
  method: SkillReviewMethod;
}

export interface SkillReviewQueueResponse {
  suggestions: SkillReviewSuggestion[];
}

export interface SkillMergeResponse {
  candidate_id: string;
  into_id: string;
  job_skills_moved: number;
  job_skills_deduped: number;
  user_skills_moved: number;
  user_skills_deduped: number;
  alias_added: string;
}

export interface SkillDismissResponse {
  candidate_id: string;
  dismissed: boolean;
}

/** Admin skills canonicalization review (superadmin JWT). */
export const adminSkills = {
  reviewQueue: (token: string, limit = 20) =>
    apiFetch<SkillReviewQueueResponse>(
      `/admin/skills/review-queue?limit=${encodeURIComponent(String(limit))}`,
      { token }
    ),
  merge: (token: string, candidateId: string, intoId: string) =>
    apiFetch<SkillMergeResponse>(
      `/admin/skills/${encodeURIComponent(candidateId)}/merge`,
      { method: "POST", token, body: JSON.stringify({ into_id: intoId }) }
    ),
  dismiss: (token: string, candidateId: string) =>
    apiFetch<SkillDismissResponse>(
      `/admin/skills/${encodeURIComponent(candidateId)}/dismiss`,
      { method: "POST", token, body: "{}" }
    ),
};

export interface TierConfigRow {
  tier: string;
  display_name: string;
  price_ngwee: number;
  matches_limit: number;
  sort_order: number;
  billing_period_days?: number;
  checkout_price_ngwee?: number | null;
  promotion_active?: boolean | null;
  marketing_blurb?: string | null;
  is_highlighted?: boolean;
}

export interface TierConfigPatch {
  price_ngwee: number;
  matches_limit: number;
  marketing_blurb?: string | null;
  is_highlighted?: boolean;
}

export interface TierConfigList {
  tiers: TierConfigRow[];
  welcome_match_bonus?: number | null;
  welcome_match_bonus_until?: string | null;
  promo_until?: string | null;
}

/** Public pricing catalog; pass token for personalized checkout prices. */
export const tiers = {
  list: (token?: string | null) =>
    apiFetch<TierConfigList>("/tiers", token ? { token } : undefined),
};

/** Superadmin tier pricing editor (legacy bulk PUT). */
export const adminTierConfig = {
  get: (token: string) =>
    apiFetch<TierConfigList>("/admin/tier-config", { token }),
  update: (token: string, tiersPayload: TierConfigRow[]) =>
    apiFetch<TierConfigList>("/admin/tier-config", {
      method: "PUT",
      token,
      body: JSON.stringify({ tiers: tiersPayload }),
    }),
};

/** Admin tier config — GET list + PATCH per tier (superadmin JWT). */
export const adminTiers = {
  list: (token: string) => apiFetch<TierConfigList>("/admin/tiers", { token }),
  patch: (token: string, tierName: string, data: TierConfigPatch, billingPeriodDays: number = 30) =>
    apiFetch<TierConfigRow>(`/admin/tiers/${encodeURIComponent(tierName)}?billing_period_days=${billingPeriodDays}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
};

export const adminReferrals = {
  getConfig: (token: string) =>
    apiFetch<{ configs: ReferralConfigRow[] }>("/admin/referrals/config", { token }),
  updateConfig: (token: string, rewardType: string, data: Partial<ReferralConfigRow>) =>
    apiFetch<{ config: ReferralConfigRow }>(`/admin/referrals/config/${rewardType}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
  getPayouts: (token: string) =>
    apiFetch<{ payouts: ReferralPayoutRow[] }>("/admin/referrals/payouts", { token }),
  markPaid: (token: string, rewardId: string) =>
    apiFetch<{ message: string }>(`/admin/referrals/payouts/${rewardId}/mark-paid`, {
      method: "POST",
      token,
    }),
};

export interface ReferralConfigRow {
  reward_type: string;
  required_count: number;
  reward_value: number;
  is_active: boolean;
  updated_at?: string;
}

export interface ReferralPayoutRow {
  id: string;
  user_id: string;
  phone: string | null;
  amount_ngwee: number;
  created_at: string;
}

export type ReferralRewardType = "matches" | "cash" | "tier_promo";
export type ReferralRewardStatus = "pending_payout" | "credited" | "rejected";

export interface ReferralRewardRow {
  id: string;
  reward_type: ReferralRewardType;
  reward_value: number;
  milestone_count: number;
  status: ReferralRewardStatus;
  earned_at: string;
}

export interface ReferralMilestoneProgress {
  reward_type: ReferralRewardType;
  required_count: number;
  reward_value: number;
  current_count: number;
  progress_pct: number;
  is_active: boolean;
}

export interface ReferralDashboard {
  referral_code: string;
  trackable_invite_path: string;
  clicks_count: number;
  signups_count: number;
  qualified_count: number;
  paid_referrals_count: number;
  referral_match_bonus: number;
  rewards: ReferralRewardRow[];
  milestones: ReferralMilestoneProgress[];
}

export const referralsApi = {
  getDashboard: (token: string) =>
    apiFetch<ReferralDashboard>("/referrals/dashboard", { token }),
};

export interface FaqRow {
  id: string;
  question: string;
  answer: string;
  is_active: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface FaqList {
  faqs: FaqRow[];
}

export interface FaqCreate {
  question: string;
  answer: string;
  is_active?: boolean;
  sort_order?: number;
}

export interface FaqUpdate {
  question?: string;
  answer?: string;
  is_active?: boolean;
  sort_order?: number;
}

export const adminFaqs = {
  list: (token: string) => apiFetch<FaqList>("/admin/faqs", { token }),
  create: (token: string, body: FaqCreate) =>
    apiFetch<FaqRow>("/admin/faqs", {
      method: "POST",
      token,
      body: JSON.stringify(body),
    }),
  patch: (token: string, id: string, body: FaqUpdate) =>
    apiFetch<FaqRow>(`/admin/faqs/${id}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(body),
    }),
  delete: (token: string, id: string) =>
    apiFetch<{ success: boolean }>(`/admin/faqs/${id}`, {
      method: "DELETE",
      token,
    }),
};

export const publicFaqs = {
  list: () => apiFetch<FaqList>("/faqs"),
};

// ── CV ──
// @openapi TopMatchPreview
export interface TopMatchPreview {
  match_id?: string | null;
  job_id?: string | null;
  job_title?: string | null;
  company?: string | null;
  location?: string | null;
  score: number;
  matched_skills: string[];
}

// @openapi CVUploadResult
export interface CVUploadResult {
  // Sync path (200 OK) — present when LLM parse succeeds inline:
  cv_id?: string;
  parsed_skills?: string[];
  experience_summary?: string;
  parsing_confidence?: number;
  /** F1: top matches computed at upload time for the immediate on-screen
   *  reveal. Empty when quota is exhausted or matching was deferred. */
  top_matches?: TopMatchPreview[];

  // Queue path (202 Accepted) — present when parse is deferred:
  queued?: boolean;
  queue_id?: string;
  message?: string;
}

// @openapi CVAnalysisResponse
export interface CVAnalysis {
  overall: number;
  skills: number;
  format: number;
  impact: number;
  strengths: string[];
  improvements: string[];
  cached: boolean;
}

export interface CVGenerateResult {
  cv_generation_id: string;
  content: string;
  word_count: number;
  job_title: string;
  company: string | null;
  /** Structured CV from the LLM (task #59). Null on legacy responses or
   *  when /cv/generate falls through to the free-text path. Templates
   *  prefer this when present; the `content` field stays for clipboard
   *  copy and the legacy parseCv.ts fallback. */
  sections?: CVSections | null;
}

export interface CVGenerationSummary {
  id: string;
  job_title: string;
  company: string | null;
  word_count: number;
  created_at: string | null;
}

export interface CVGenerationDetail extends CVGenerationSummary {
  content: string;
  /** Structured CV re-loaded from cv_generations.metadata.sections.
   *  Null on rows created before structured generation shipped. */
  sections?: CVSections | null;
}

export interface BuildFromScratchPayload {
  summary: string;
  basics: {
    full_name: string;
    phone: string;
    email: string;
    location: string;
    headline: string;
  };
  experience: Array<{
    title: string;
    company: string;
    location: string;
    start_date: string;
    end_date: string;
    achievements: string[];
  }>;
  education: Array<{
    degree: string;
    institution: string;
    location: string;
    start_date: string;
    end_date: string;
    gpa: string;
  }>;
  skills: string[];
  style: {
    template: "modern" | "classic" | "compact";
    accent_color: string;
    show_summary: boolean;
  };
}

export interface BuildFromScratchResult {
  cv_id: string;
  pdf_url: string;
  storage_path: string;
  render_time_ms: number;
}

function parseUploadProblemDetail(
  body: Record<string, unknown>,
  fallbackStatusText: string
): { message: string; code?: string; problem?: Record<string, unknown> } {
  const parsed = parseProblemBody(body, fallbackStatusText);
  return { ...parsed, problem: body };
}

export const cv = {
  upload: async (token: string, file: File): Promise<CVUploadResult> => {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch(`${API_BASE}/cv/upload`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    });
    if (!res.ok) {
      const body = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      const { message, code, problem } = parseUploadProblemDetail(body, res.statusText);
      throw new ApiError(res.status, message, code, problem);
    }
    return res.json() as Promise<CVUploadResult>;
  },
  analyze: (token: string) =>
    apiFetch<CVAnalysis>("/cv/analyze", { method: "POST", token, body: "{}" }),
  generate: (
    token: string,
    data: { job_title: string; company?: string; job_description?: string; job_id?: string }
  ) =>
    apiFetch<CVGenerateResult>("/cv/generate", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  listGenerations: (token: string) =>
    apiFetch<{ generations: CVGenerationSummary[] }>("/cv/generations", { token }),
  getGeneration: (token: string, id: string) =>
    apiFetch<CVGenerationDetail>(`/cv/generations/${encodeURIComponent(id)}`, { token }),
  buildFromScratch: (token: string, data: BuildFromScratchPayload) =>
    apiFetch<BuildFromScratchResult>("/cv/build-from-scratch", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  suggestSummary: (
    token: string,
    data: { strengths: string[]; headline?: string; full_name?: string }
  ) =>
    apiFetch<{ summary: string }>("/cv/suggest-summary", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  suggestBullets: (
    token: string,
    data: { title: string; company: string; context?: string }
  ) =>
    apiFetch<{ bullets: string[] }>("/cv/suggest-bullets", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  suggestSkills: (token: string, q: string, limit = 12) =>
    apiFetch<{ skills: Array<{ name: string }> }>(
      `/cv/skills/suggest?q=${encodeURIComponent(q)}&limit=${limit}`,
      { token }
    ),
  tailorForMatch: (token: string, matchId: string) =>
    apiFetch<MatchTailorCvResult>(
      `/matches/${encodeURIComponent(matchId)}/tailor-cv`,
      { method: "POST", token, body: "{}" }
    ),
};

export interface MatchTailorCvResult {
  generation_id: string;
  markdown: string;
  word_count: number;
  job_title: string;
  company?: string | null;
  cached?: boolean;
  duration_ms?: number | null;
  estimated_cost_usd?: number | null;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
}

// ── Jobs ──

// Mirrors apps/backend/app/schemas/jobs.py::EmploymentType / WorkArrangement.
// Keep this in sync — they're the canonical wire-shape strings used by
// the filter query params and stored in jobs.employment_type / jobs.work_arrangement.
export type EmploymentType =
  | "full_time"
  | "part_time"
  | "contract"
  | "freelance"
  | "internship"
  | "temporary";

export type WorkArrangement = "remote" | "hybrid" | "on_site";

export type PayFrequency = "monthly" | "annual" | "hourly" | "daily";

export interface Job {
  id: string;
  title: string;
  company: string | null;
  company_id?: string | null;
  company_slug?: string | null;
  location: string | null;
  closing_date: string | null;
  posted_at?: string | null;
  quality_score: number;
  skills: string[];
  requirements?: string[] | null;
  skills_required?: string[] | null;
  description: string | null;
  salary_min?: number | null;
  salary_max?: number | null;
  source?: string | null;
  source_url?: string | null;
  apply_url?: string | null;
  apply_email?: string | null;
  contact_phone?: string | null;
  apply_source?: string | null;
  description_markdown?: string | null;
  description_html?: string | null;
  section_html?: Record<string, string> | null;
  section_responsibilities?: string | null;
  section_requirements?: string | null;
  section_benefits?: string | null;
  section_how_to_apply?: string | null;
  section_about?: string | null;
  is_active?: boolean;
  visibility_status?: "open" | "recently_closed" | "archived" | null;
  deactivation_reason?: string | null;
  closure_reason?: string | null;
  closed_at?: string | null;
  deep_enriched_at?: string | null;
  admin_published?: boolean | null;
  scraping_sources?: ScrapingSourceEntry[] | null;
  // Branded 1080x1080 card in the public social-cards bucket (migration
  // 176); served as the page og:image so WhatsApp previews show the card.
  social_card_url?: string | null;

  // ── task #60: richer job ad shape ───────────────────────────────────
  // All optional + nullable so legacy rows (pre-migration 016) still
  // satisfy the type. Frontend renders fields only when truthy / non-empty.
  employment_type?: EmploymentType | null;
  work_arrangement?: WorkArrangement | null;
  hybrid_days_per_week?: number | null;
  benefits?: string[] | null;
  application_instructions?: string | null;
  reporting_structure?: string | null;
  manages_others?: number | null;
  interview_process?: string | null;
  tools_tech_stack?: string[] | null;
  success_metrics?: string | null;
  company_description?: string | null;
  reference_number?: string | null;
  currency?: string | null;
  pay_frequency?: PayFrequency | null;
  bonus_structure?: string | null;
  equity_offered?: boolean | null;
  // True when the posting requires a ZAQA (Zambia Qualifications Authority)
  // certificate — drives the "ZAQA required" ribbon on cards + detail pages.
  requires_zaqa?: boolean | null;
}

export interface JobListResponse {
  jobs: Job[];
  total: number;
  page: number;
  pages: number;
}

export const jobs = {
  list: (params?: {
    page?: number;
    search?: string;
    location?: string;
    sort?: "relevance" | "recent" | "closing";
    skills?: string[];
    source?: string[];
    employment_type?: EmploymentType[];
    work_arrangement?: WorkArrangement[];
    has_salary?: boolean;
    saved_only?: boolean;
    include_closed?: boolean;
    include_archived?: boolean;
    closed_only?: boolean;
    seniority_level?: string[];
  }) => {
    const query = new URLSearchParams();
    if (params?.page) query.set("page", String(params.page));
    if (params?.search) query.set("search", params.search);
    if (params?.location) query.set("location", params.location);
    if (params?.sort) query.set("sort", params.sort);
    if (params?.skills?.length) query.set("skills", params.skills.join(","));
    if (params?.source?.length) query.set("source", params.source.join(","));
    if (params?.employment_type?.length)
      query.set("employment_type", params.employment_type.join(","));
    if (params?.work_arrangement?.length)
      query.set("work_arrangement", params.work_arrangement.join(","));
    if (params?.has_salary) query.set("has_salary", "true");
    if (params?.saved_only) query.set("saved_only", "true");
    if (params?.include_closed) query.set("include_closed", "true");
    if (params?.include_archived) query.set("include_archived", "true");
    if (params?.closed_only) query.set("closed_only", "true");
    if (params?.seniority_level?.length)
      query.set("seniority_level", params.seniority_level.join(","));
    const token = getToken();
    return apiFetch<JobListResponse>(`/jobs?${query}`, { token });
  },
  get: (jobId: string) => {
    const token = getToken();
    return apiFetch<Job>(`/jobs/${jobId}`, { token });
  },
};

export const savedJobs = {
  list: (token: string) =>
    apiFetch<SavedJobsListResponse>("/users/me/saved-jobs", { token }),
  updateStatus: (
    token: string,
    jobId: string,
    body: ApplicationStatusUpdate,
  ) =>
    apiFetch<ApplicationStatusResponse>(
      `/users/me/saved-jobs/${jobId}/status`,
      {
        method: "PATCH",
        token,
        body: body as unknown as ApiJsonBody,
      },
    ),
  save: (token: string, jobId: string) =>
    apiFetch<{ saved: boolean }>(`/jobs/${jobId}/save`, {
      method: "POST",
      token,
    }),
  unsave: (token: string, jobId: string) =>
    apiFetch<void>(`/jobs/${jobId}/save`, { method: "DELETE", token }),
};

export type ApplicationStatus =
  | "saved"
  | "applied"
  | "interviewing"
  | "offered"
  | "closed_won"
  | "closed_lost";

export interface SavedJobApplication {
  job: Job;
  application_status: ApplicationStatus;
  status_updated_at: string | null;
  application_notes: string | null;
  interview_date: string | null;
}

export interface SavedJobsListResponse {
  jobs: Job[];
  applications?: SavedJobApplication[];
}

export interface ApplicationStatusUpdate {
  status: ApplicationStatus;
  notes?: string | null;
  interview_date?: string | null;
}

export interface ApplicationStatusResponse {
  job_id: string;
  application_status: ApplicationStatus;
  status_updated_at: string | null;
  application_notes: string | null;
  interview_date: string | null;
}

export type InAppNotificationType =
  | "web_push"
  | "tier_expiry"
  | "invoice"
  | "admin_broadcast";

export interface InAppNotification {
  id: string;
  type: InAppNotificationType;
  payload: Record<string, unknown>;
  read_at: string | null;
  created_at: string;
}

export interface InAppNotificationList {
  items: InAppNotification[];
  unread_count: number;
}

export const notifications = {
  list: (token: string, limit = 20, offset = 0) =>
    apiFetch<InAppNotificationList>(
      `/notifications?limit=${limit}&offset=${offset}`,
      { token },
    ),
  markRead: (token: string, notificationId: string) =>
    apiFetch<{ notification: InAppNotification }>(
      `/notifications/${encodeURIComponent(notificationId)}/read`,
      { method: "PATCH", token },
    ),
  markAllRead: (token: string) =>
    apiFetch<{ updated: number }>(`/notifications/read-all`, {
      method: "POST",
      token,
    }),
};

export interface SavedSearchFilters {
  search?: string | null;
  location?: string | null;
  skills?: string[] | null;
  employment_type?: string | null;
  work_arrangement?: string | null;
  sort?: string | null;
  has_salary?: boolean | null;
}

export interface SavedSearch {
  id: string;
  name: string;
  filters: SavedSearchFilters;
  created_at: string;
  updated_at: string;
}

export const savedSearches = {
  list: (token: string) =>
    apiFetch<{ items: SavedSearch[] }>("/users/me/saved-searches", { token }),
  create: (token: string, body: { name: string; filters: SavedSearchFilters }) =>
    apiFetch<SavedSearch>("/users/me/saved-searches", {
      method: "POST",
      token,
      body: JSON.stringify(body),
    }),
  remove: (token: string, id: string) =>
    apiFetch<void>(`/users/me/saved-searches/${encodeURIComponent(id)}`, {
      method: "DELETE",
      token,
    }),
};

// ── Matches ──
export interface MatchData {
  id: string;
  /** When this match row was created / last refreshed for the user. */
  created_at: string | null;
  score: number;
  vector_score: number;
  skill_score: number;
  bonus_score: number;
  semantic_score?: number;
  skills_score?: number;
  /** Experience fit component (0–15 under v2 scoring). */
  experience_score?: number | null;
  location_score?: number | null;
  recency_score?: number | null;
  matched_skills: string[];
  missing_skills: string[];
  /** Distinct non-generic skills shared with the job (migration 192). */
  skills_matched_count?: number | null;
  /** Non-generic skills the job lists; null/absent when unknown. */
  job_skills_total?: number | null;
  explanation: string | null;
  job: {
    id: string;
    title: string;
    company: string | null;
    location: string | null;
    closing_date: string | null;
    salary_min?: number | null;
    salary_max?: number | null;
    // Backend's Job pydantic model includes these — frontend type was
    // truncated, leaving the /matches Apply button dead. Restored here.
    apply_url?: string | null;
    apply_email?: string | null;
    source_url?: string | null;
    apply_source?: string | null;
    is_active?: boolean;
    visibility_status?: "open" | "recently_closed" | "archived" | null;
  };
}

export const analytics = {
  trackEvent: (
    token: string,
    event: string,
    properties: Record<string, unknown>
  ) =>
    apiFetch<void>("/analytics/events", {
      method: "POST",
      token,
      body: { event, properties },
    }),
};

export interface MatchListResponse {
  matches: MatchData[];
  remaining_quota: number;
  matches_used?: number;
  credited_count?: number;
  matches_limit?: number;
  matches_unlimited?: boolean;
  last_batch_run_at?: string | null;
  from_cache?: boolean;
}

/** POST /matches/refresh — MatchList plus optional onboarding message. */
export interface MatchRefreshResponse extends MatchListResponse {
  message?: string | null;
  /** True during first-time on-demand matching — show progress until next refresh. */
  refresh_computing?: boolean;
}

export const matches = {
  get: (
    token: string,
    opts?: {
      minScore?: number;
      limit?: number;
      includeClosed?: boolean;
      includeArchived?: boolean;
    },
  ) => {
    const query = new URLSearchParams();
    if (opts?.minScore != null) query.set("min_score", String(opts.minScore));
    if (opts?.limit != null) query.set("limit", String(opts.limit));
    if (opts?.includeClosed) query.set("include_closed", "true");
    if (opts?.includeArchived) query.set("include_archived", "true");
    const qs = query.toString();
    return apiFetch<MatchListResponse>(`/matches${qs ? `?${qs}` : ""}`, { token });
  },
  refresh: (token: string, minScore?: number) =>
    apiFetch<MatchRefreshResponse>(
      // Use a null check, not truthiness: callers pass minScore=0 to fetch
      // every stored match and filter client-side. A truthy check dropped
      // the param for 0, letting the backend fall back to min_score=50 and
      // silently hiding matches scored 35–49 after a refresh.
      `/matches/refresh${minScore != null ? `?min_score=${minScore}` : ""}`,
      { method: "POST", token }
    ),
  /**
   * @deprecated Prefer `matches.refresh` (POST /matches/refresh).
   * Legacy on-demand match queue; OpenAPI marks /matches/trigger as legacy.
   */
  trigger: (token: string) =>
    apiFetch<{ message: string; estimated_seconds?: number }>("/matches/trigger", {
      method: "POST",
      token,
    }),
  dismiss: (
    token: string,
    matchId: string,
    body?: {
      reason?:
        | "not_relevant"
        | "wrong_location"
        | "salary_too_low"
        | "experience_mismatch"
        | "already_applied"
        | "other";
      note?: string;
    },
  ) =>
    apiFetch<{ match_id: string; status: string; reason?: string | null; note?: string | null }>(
      `/matches/${encodeURIComponent(matchId)}/dismiss`,
      {
        method: "POST",
        token,
        body: body ? JSON.stringify(body) : undefined,
      },
    ),
};

export interface PushSubscribeBody {
  endpoint: string;
  keys: { p256dh: string; auth: string };
  expirationTime?: number | null;
}

export const push = {
  subscribe: (token: string, body: PushSubscribeBody) =>
    apiFetch<{ ok: boolean; message: string }>("/push/subscribe", {
      method: "POST",
      token,
      body: JSON.stringify(body),
    }),
};

// ── Subscription ──
export interface Subscription {
  tier: string;
  matches_used: number;
  matches_limit: number;
  matches_unlimited?: boolean;
  active: boolean;
  expires_at: string | null;
  welcome_match_bonus?: number | null;
  welcome_match_bonus_until?: string | null;
  promo_until?: string | null;
  welcome_bonus_active?: boolean | null;
}

export interface PaymentVerifyResult {
  status: string;
  tier: string;
  reference: string;
  payment_id?: string | null;
  message: string;
}

export interface PaymentHistoryRow {
  id: string;
  amount: number;
  currency: string;
  payment_method: string;
  provider?: string | null;
  status: string;
  created_at?: string | null;
  completed_at?: string | null;
}

export interface PaymentHistoryList {
  payments: PaymentHistoryRow[];
  total: number;
}

export interface InvoiceDetail {
  invoice_number: string;
  payment_id: string;
  reference: string;
  status: string;
  amount_ngwee: number;
  amount_kwacha: number;
  currency: string;
  tier: string;
  tier_label: string;
  payment_method: string;
  provider?: string | null;
  issued_at?: string | null;
  customer_name: string;
  customer_email?: string | null;
  customer_phone?: string | null;
}

export interface SubscriptionCancelResult {
  status: string;
  message: string;
  tier: string;
  active_until?: string | null;
  cancelled_at: string;
}

export const subscription = {
  get: (token: string) => apiFetch<Subscription>("/subscription", { token }),
  listPayments: (token: string, limit = 50) =>
    apiFetch<PaymentHistoryList>(`/subscription/payments?limit=${limit}`, { token }),
  /** @deprecated Use verifyPayment after Lenco widget onSuccess */
  pay: (
    token: string,
    data: { tier: string; payment_method: string; phone: string }
  ) =>
    apiFetch<{ message: string; transaction_id: string }>(
      "/subscription/pay",
      { method: "POST", token, body: JSON.stringify(data) }
    ),
  verifyPayment: (token: string, data: { reference: string; tier: string; billing_period_days?: number }) =>
    apiFetch<PaymentVerifyResult>("/subscription/verify-payment", {
      method: "POST",
      token,
      body: JSON.stringify(data),
    }),
  getInvoice: (token: string, paymentId: string) =>
    apiFetch<InvoiceDetail>(`/subscription/payments/${paymentId}/invoice`, { token }),
  emailInvoice: (token: string, paymentId: string) =>
    apiFetch<{ status: string; invoice_number: string }>(
      `/subscription/payments/${paymentId}/invoice/email`,
      { method: "POST", token },
    ),
  cancel: (token: string) =>
    apiFetch<SubscriptionCancelResult>("/subscription/cancel", {
      method: "POST",
      token,
    }),
};

// ── Health ──
export const health = {
  check: () => apiFetch<{ status: string }>("/health"),
};

// ── Data rights / consent (privacy settings) ──
export type ConsentType =
  | "terms_of_service"
  | "privacy_policy"
  | "marketing_email"
  | "marketing_whatsapp"
  | "analytics_cookies"
  | "third_party_data_sharing";

export interface ConsentRecordResponse {
  consent_type: ConsentType;
  granted: boolean;
  granted_at: string;
  legal_doc_version?: string | null;
}

export interface ConsentStatusResponse {
  consents: Partial<Record<ConsentType, boolean>>;
  last_updated: Partial<Record<ConsentType, string>>;
}

export const dataRights = {
  getConsentStatus: (token: string) =>
    apiFetch<ConsentStatusResponse>("/users/me/consent", { token }),
  recordConsent: (token: string, consentType: ConsentType, granted: boolean) =>
    apiFetch<{ consent: ConsentRecordResponse }>("/users/me/consent", {
      method: "POST",
      token,
      body: JSON.stringify({ consent_type: consentType, granted }),
    }),
};

// ── Cover letter ──
export interface CoverLetterVersionDetail {
  id: string;
  version_number: number;
  parent_version_id: string | null;
  generated_by: "ai" | "user_edit";
  created_at: string;
  label: string;
  content_md: string;
}

export interface CoverLetterVersionsResponse {
  versions: CoverLetterVersionDetail[];
  latest: CoverLetterVersionDetail | null;
}

export interface CoverLetterSaveResult {
  id: string;
  version_number: number;
  generated_by: "ai" | "user_edit";
  created_at: string;
  word_count: number;
}

export interface MatchCoverLetterGenerateResult {
  content: string;
  word_count: number;
  version_id: string;
  version_number: number;
}

export const coverLetter = {
  generate: (token: string, jobId: string) =>
    apiFetch<{ content: string; word_count: number; document_id: string }>(
      `/jobs/${jobId}/generate-cover-letter`,
      {
        method: "POST",
        token,
      }
    ),
  generateForMatch: (token: string, matchId: string) =>
    apiFetch<MatchCoverLetterGenerateResult>(
      `/matches/${encodeURIComponent(matchId)}/cover-letter/generate`,
      { method: "POST", token }
    ),
  listVersions: (token: string, matchId: string) =>
    apiFetch<CoverLetterVersionsResponse>(
      `/matches/${encodeURIComponent(matchId)}/cover-letter/versions`,
      { token }
    ),
  save: (
    token: string,
    matchId: string,
    body: {
      content_md: string;
      parent_version_id?: string | null;
      source?: "ai" | "user_edit";
    }
  ) =>
    apiFetch<CoverLetterSaveResult>(
      `/matches/${encodeURIComponent(matchId)}/cover-letter/save`,
      {
        method: "POST",
        token,
        body: JSON.stringify({
          content_md: body.content_md,
          parent_version_id: body.parent_version_id ?? null,
          source: body.source ?? "user_edit",
        }),
      }
    ),
};

// ── Interview prep ──
export interface InterviewPrepResult {
  content: string;
  word_count: number;
  job_title: string;
  company: string | null;
  cached: boolean;
}

export const interviewPrep = {
  generate: (token: string, jobId: string) =>
    apiFetch<InterviewPrepResult>("/interview-prep/generate", {
      method: "POST",
      token,
      body: JSON.stringify({ job_id: jobId }),
    }),
};

// ── Bwana Interview (mock + aptitude) ──
export type AptitudePack = "numerical" | "verbal" | "abstract";

export interface MockInterviewStartResult {
  session_id: string;
  question: string;
  question_number: number;
  total_questions: number;
}

export interface MockInterviewAnswerResult {
  session_id: string;
  progress: {
    star_score: number;
    feedback: string;
    question_number: number;
    total_questions: number;
  } | null;
  next_question: string | null;
  final_summary: {
    overall_score: number;
    strengths: string[];
    improvements: string[];
    practice_areas: string[];
  } | null;
}

export interface AptitudeQuestion {
  id: string;
  question_text: string;
  options: { label: string; value: string }[];
}

export interface AptitudePackResult {
  pack: AptitudePack;
  time_limit_seconds: number;
  questions: AptitudeQuestion[];
}

export interface AptitudeScoreResult {
  pack: AptitudePack;
  score: number;
  percentile: number;
  correct_count: number;
  total_questions: number;
}

export interface InterviewHistoryResult {
  mock_sessions: {
    id: string;
    role_label: string;
    overall_score: number | null;
    created_at: string | null;
  }[];
  aptitude_scores: {
    id: string;
    pack: string;
    score: number;
    percentile: number | null;
    elapsed_seconds: number | null;
    completed_at: string | null;
  }[];
}

export const bwanaInterview = {
  mockStart: (token: string, roleLabel: string) =>
    apiFetch<MockInterviewStartResult>("/interview/mock/start", {
      method: "POST",
      token,
      body: JSON.stringify({ role_label: roleLabel }),
    }),
  mockAnswer: (token: string, sessionId: string, answer: string) =>
    apiFetch<MockInterviewAnswerResult>("/interview/mock/answer", {
      method: "POST",
      token,
      body: JSON.stringify({ session_id: sessionId, answer }),
    }),
  aptitudePack: (token: string, pack: AptitudePack) =>
    apiFetch<AptitudePackResult>(`/interview/aptitude/pack/${pack}`, { token }),
  aptitudeScore: (
    token: string,
    pack: AptitudePack,
    answers: { question_id: string; value: string }[],
    elapsedSeconds: number,
  ) =>
    apiFetch<AptitudeScoreResult>("/interview/aptitude/score", {
      method: "POST",
      token,
      body: JSON.stringify({
        pack,
        answers,
        elapsed_seconds: elapsedSeconds,
      }),
    }),
  history: (token: string) =>
    apiFetch<InterviewHistoryResult>("/interview/history", { token }),
};

// ── Data-subject rights (task #63) ──
// @openapi AccountDeletionResult
export interface AccountDeletionResult {
  deleted: boolean;
  already_deleted: boolean;
  user_id: string | null;
}

export const me = {
  /**
   * Triggers /api/v1/me/export. Bypasses the JSON helper because the
   * server streams an attachment — we want to surface it to the user
   * as a download rather than reading it into JS memory and stringifying
   * a second time. Uses the same auth + base URL as the rest of the
   * client.
   */
  export: async (token: string): Promise<void> => {
    const res = await fetch(`${API_BASE}/me/export`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      const body = await res.json().catch(() => ({ detail: res.statusText }));
      throw new ApiError(res.status, body.detail || "Could not export data");
    }
    const blob = await res.blob();
    // Pull the suggested filename from Content-Disposition; fall back to
    // a sensible default so the download still works if the header is
    // stripped by a proxy.
    const cd = res.headers.get("content-disposition") || "";
    const match = cd.match(/filename="?([^"]+)"?/i);
    const filename = match?.[1] || `zedapply-data-export-${new Date().toISOString().slice(0, 10)}.json`;

    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  /**
   * DELETE /api/v1/me with a phone confirmation in the body. The phone
   * is sent verbatim — the backend does a byte-exact compare against
   * the stored phone, so any whitespace or case difference is rejected.
   */
  deleteAccount: (token: string, confirmPhone: string) =>
    apiFetch<AccountDeletionResult>("/me", {
      method: "DELETE",
      token,
      body: JSON.stringify({ confirm_phone: confirmPhone }),
    }),
};

// ── Bwana chat assistant ──
export type BwanaChatSource = "faq" | "llm" | "escalated";

export interface BwanaChatResponse {
  response: string;
  source: BwanaChatSource;
  took_ms: number;
  session_id: string;
  escalation_ticket_id?: string | null;
  intent_id?: string | null;
}

export interface BwanaPublicConfig {
  chatbot_display_name: string;
  support_email: string;
  support_phone: string;
  escalation_sla_hours: number;
  enable_yearly_pricing: boolean;
}

export interface FaqIntentItem {
  intent_id: string;
  enabled: boolean;
  triggers: string[];
  response: string;
}

export interface BwanaConfig {
  id?: number;
  chatbot_display_name: string;
  operator_display_name: string;
  support_email: string;
  support_phone: string;
  escalation_whatsapp_phone: string;
  escalation_sla_hours: number;
  human_escalation_reply_template: string;
  unsatisfied_reply_template: string;
  contact_admin_reply_template: string;
  public_knowledge_extra: string;
  faq_intents_json: FaqIntentItem[];
  enable_email_escalation: boolean;
  enable_user_escalation_ack: boolean;
  user_escalation_ack_template: string;
  enable_yearly_pricing: boolean;
  updated_at?: string | null;
  updated_by?: string | null;
}

export interface BwanaAnalyticsSummary {
  period_days: number;
  total_messages: number;
  total_escalations: number;
  escalation_rate_percent: number;
  messages_by_source: Record<string, number>;
  escalations_by_reason: Record<string, number>;
  top_faq_intents: { intent_id: string; count: number }[];
  unique_sessions: number;
  faq_turns: number;
  llm_turns: number;
  escalated_turns: number;
  bwana_llm_cost_usd: number;
  bwana_llm_requests: number;
  pipeline_mode: "in_process" | "n8n";
  n8n_fallback_events: number | null;
  analytics_source: "live" | "stub";
}

export interface BwanaConversationSummary {
  user_id: string;
  session_id: string;
  message_count: number;
  last_activity_at?: string | null;
  preview: string;
}

export interface BwanaConversationList {
  items: BwanaConversationSummary[];
  total: number;
  q?: string | null;
  limit: number;
  offset: number;
}

export type BwanaConfigPatch = Partial<
  Omit<BwanaConfig, "id" | "updated_at" | "updated_by">
>;

export interface BwanaConfigPreview {
  system_prompt_preview: string;
  char_count: number;
  system_prompt_version: string;
}

export type AdminNotificationTargetAudience =
  | "all"
  | "tier"
  | "location"
  | "activity"
  | "alert_frequency";

export interface AdminNotificationCreate {
  title: string;
  body: string;
  url?: string;
  target_audience: AdminNotificationTargetAudience;
  target_tier?: string;
  /** Value for a segment audience (province, "active"/"dormant", "daily"/"weekly"). */
  segment_value?: string;
  /** Skills targeting — ANDs with the audience (users whose CV has any of these). */
  target_skills?: string[];
  // Sponsored ad (paid placement from another company).
  is_sponsored?: boolean;
  advertiser_name?: string;
  advertiser_logo_url?: string;
  /** External advertiser landing URL (distinct from the internal deep-link url). */
  click_url?: string;
  scheduled_at?: string;
}

export interface AdminNotificationCreateResponse {
  campaign_id: string;
  status: "scheduled" | "sending" | "completed";
  target_audience: AdminNotificationTargetAudience;
  target_tier?: string | null;
  segment_value?: string | null;
  recipients_queued: number;
  scheduled_at?: string | null;
  message: string;
}

export type AdminNotificationCampaignStatus =
  | "pending"
  | "scheduled"
  | "sending"
  | "completed"
  | "failed"
  | "cancelled";

export interface AdminNotificationCampaignSummary {
  id: string;
  title: string;
  status: AdminNotificationCampaignStatus;
  target_audience: AdminNotificationTargetAudience;
  target_tier?: string | null;
  segment_value?: string | null;
  created_at: string;
  scheduled_at?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  recipients_queued: number;
  recipients_sent: number;
  recipients_skipped: number;
  recipients_failed: number;
  is_sponsored?: boolean;
  advertiser_name?: string | null;
  clicks?: number;
}

export interface AdminNotificationCampaignList {
  campaigns: AdminNotificationCampaignSummary[];
}

export const adminNotifications = {
  create: (token: string, body: AdminNotificationCreate) =>
    apiFetch<AdminNotificationCreateResponse>("/admin/notifications", {
      method: "POST",
      token,
      body: JSON.stringify(body),
    }),
  listCampaigns: (token: string, limit = 20) =>
    apiFetch<AdminNotificationCampaignList>(
      `/admin/notifications/campaigns?limit=${limit}`,
      { token },
    ),
};

export const bwana = {
  chat: (message: string, sessionId?: string) =>
    apiFetch<BwanaChatResponse>("/bwana/chat", {
      method: "POST",
      token: getToken(),
      body: {
        message,
        ...(sessionId ? { session_id: sessionId } : {}),
      },
    }),
  publicConfig: () => apiFetch<BwanaPublicConfig>("/bwana/public-config"),
};

export const adminBwana = {
  getConfig: (token: string) =>
    apiFetch<BwanaConfig>("/admin/bwana/config", { token }),
  patchConfig: (token: string, body: BwanaConfigPatch) =>
    apiFetch<BwanaConfig>("/admin/bwana/config", {
      method: "PATCH",
      token,
      body: JSON.stringify(body),
    }),
  preview: (token: string) =>
    apiFetch<BwanaConfigPreview>("/admin/bwana/config/preview", { token }),
  testEscalation: (token: string) =>
    apiFetch<{ status: string; detail: string }>("/admin/bwana/test-escalation", {
      method: "POST",
      token,
    }),
  analytics: (token: string, days = 7) =>
    apiFetch<BwanaAnalyticsSummary>(
      `/admin/bwana/analytics?days=${encodeURIComponent(String(days))}`,
      { token },
    ),
  conversations: (
    token: string,
    opts?: { q?: string; limit?: number; offset?: number },
  ) => {
    const params = new URLSearchParams();
    if (opts?.q) params.set("q", opts.q);
    if (opts?.limit != null) params.set("limit", String(opts.limit));
    if (opts?.offset != null) params.set("offset", String(opts.offset));
    const qs = params.toString();
    return apiFetch<BwanaConversationList>(
      `/admin/bwana/conversations${qs ? `?${qs}` : ""}`,
      { token },
    );
  },
};

// ── Contact form (task #65) ──
export interface ContactSubmission {
  name: string;
  email: string;
  phone?: string;
  message: string;
}

export interface ContactResult {
  success: boolean;
  message: string;
}

export const contact = {
  submit: (data: ContactSubmission) =>
    apiFetch<ContactResult>("/contact", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

// ── Public stats (home-page social proof) ──
// @openapi PublicStats
export interface PublicStats {
  jobs_active: number;
  avg_skills_matched: number;
  hours_saved_total: number;
}

export const publicStats = {
  get: () => apiFetch<PublicStats>("/stats/public"),
};

// ── Legal docs (task #62) ──
export type LegalSlug = "privacy" | "terms" | "cookies" | "refund";

export interface AdminLegalDoc {
  slug: string;
  version: string;
  content_md: string;
  content_html: string;
  last_modified_by: string | null;
  last_modified_at: string | null;
}

export const adminLegal = {
  get: (token: string, slug: LegalSlug) =>
    apiFetch<AdminLegalDoc>(`/admin/legal/${slug}`, { token }),
  update: (
    token: string,
    slug: LegalSlug,
    data: { version: string; content_md: string },
  ) =>
    apiFetch<AdminLegalDoc>(`/admin/legal/${slug}`, {
      method: "PATCH",
      token,
      body: JSON.stringify(data),
    }),
};

// ── Employer portal (B2B) ──
export type EmployerTier = "lite" | "pro";
export type EmployerRole = "owner" | "admin" | "recruiter" | "viewer";

export interface EmployerSummary {
  id: string;
  company_name: string;
  industry?: string | null;
  size_band?: string | null;
  website?: string | null;
  verified: boolean;
}

// @openapi EmployerMeResponse
export interface EmployerMe {
  employer: EmployerSummary;
  seats: Array<{
    id: string;
    user_id: string;
    role: EmployerRole;
    invite_email?: string | null;
    accepted_at?: string | null;
  }>;
  my_role: EmployerRole;
}

export interface CandidatePreview {
  candidate_id: string;
  headline?: string | null;
  location?: string | null;
  years_experience?: number | null;
  skills: string[];
  match_hint?: string | null;
}

export interface ContactRequestRow {
  id: string;
  candidate_user_id: string;
  message_text: string;
  channel: string;
  status: string;
  candidate_consented?: boolean | null;
  candidate_phone?: string | null;
  candidate_email?: string | null;
  candidate_name?: string | null;
}

export interface ContactStatusSummary {
  pending: number;
  consented: number;
  declined: number;
  expired: number;
  draft: number;
  unavailable: number;
  total: number;
}

// @openapi EmployerSubscriptionResponse
export interface EmployerSubscription {
  tier: EmployerTier | null;
  status: string;
  active: boolean;
  contacts_used: number;
  contacts_limit: number;
  price_ngwee: number;
  current_period_end?: string | null;
}

// @openapi EmployerCheckoutResponse
export interface EmployerCheckout {
  reference: string;
  amount_ngwee: number;
  tier: EmployerTier;
  public_key: string;
  label: string;
}

// @openapi EmployerJobRow
export interface EmployerJobRow {
  id: string;
  title: string;
  company?: string | null;
  location?: string | null;
  is_active: boolean;
  listing_paid_at?: string | null;
  created_at?: string | null;
  apply_url?: string | null;
  apply_email?: string | null;
  contact_phone?: string | null;
}

// @openapi EmployerJobCheckoutResponse
export interface EmployerJobCheckout {
  job_id: string;
  reference: string;
  amount_ngwee: number;
  public_key: string;
  label: string;
}

// @openapi EmployerShortlistCreditsResponse
export interface EmployerShortlistCredits {
  credits_balance: number;
  credits_purchased_total: number;
  pack_price_ngwee: number;
  pack_credits: number;
}

// @openapi EmployerShortlistCheckoutResponse
export interface EmployerShortlistCheckout {
  reference: string;
  amount_ngwee: number;
  credits: number;
  public_key: string;
  label: string;
}

// @openapi JobShortlistCandidate
export interface JobShortlistCandidate {
  candidate_id: string;
  match_id?: string | null;
  match_score: number;
  unlocked: boolean;
  headline?: string | null;
  location?: string | null;
  years_experience?: number | null;
  skills: string[];
  matched_skills: string[];
  missing_skills: string[];
  match_hint?: string | null;
  full_name?: string | null;
  phone?: string | null;
  email?: string | null;
}

// @openapi JobShortlistResponse
export interface JobShortlist {
  job_id: string;
  job_title: string;
  candidates: JobShortlistCandidate[];
  total: number;
  unlocked_count: number;
  credits_balance: number;
}

// @openapi UnlockShortlistCandidateResponse
export interface UnlockShortlistResult {
  candidate: JobShortlistCandidate;
  credits_balance: number;
  message: string;
}

export const employer = {
  register: (
    token: string,
    body: {
      company_name: string;
      industry?: string;
      size_band?: string;
      website?: string;
    },
  ) =>
    apiFetch<{ employer: EmployerSummary }>("/employers/register", {
      method: "POST",
      token,
      body,
    }),

  me: (token: string) => apiFetch<EmployerMe>("/employers/me", { token }),

  invite: (token: string, body: { email: string; role?: EmployerRole }) =>
    apiFetch<{ seat_id: string; message: string }>("/employers/me/invite", {
      method: "POST",
      token,
      body,
    }),

  search: (token: string, params?: { skills?: string; location?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.skills) q.set("skills", params.skills);
    if (params?.location) q.set("location", params.location);
    if (params?.limit) q.set("limit", String(params.limit));
    const qs = q.toString();
    return apiFetch<{ results: CandidatePreview[]; total: number }>(
      `/employers/candidates/search${qs ? `?${qs}` : ""}`,
      { token },
    );
  },

  requestContact: (
    token: string,
    candidateId: string,
    body: { message_text: string; channel?: "whatsapp" | "email" | "both" },
  ) =>
    apiFetch<ContactRequestRow>(`/employers/candidates/${candidateId}/contact`, {
      method: "POST",
      token,
      body,
    }),

  contacts: (token: string) =>
    apiFetch<{
      contacts: ContactRequestRow[];
      total: number;
      summary: ContactStatusSummary;
    }>("/employers/me/contacts", {
      token,
    }),

  subscription: (token: string) =>
    apiFetch<EmployerSubscription>("/employers/me/subscription", { token }),

  checkout: (token: string, tier: EmployerTier) =>
    apiFetch<EmployerCheckout>("/employers/me/subscription/checkout", {
      method: "POST",
      token,
      body: { tier },
    }),

  verifyPayment: (token: string, body: { reference: string; tier: EmployerTier }) =>
    apiFetch<{ status: string; tier: string; reference: string; message: string }>(
      "/employers/me/subscription/verify-payment",
      { method: "POST", token, body },
    ),

  listJobs: (token: string) =>
    apiFetch<{ jobs: EmployerJobRow[]; total: number }>("/employers/jobs", { token }),

  createJob: (
    token: string,
    body: {
      title: string;
      description: string;
      location?: string;
      apply_url?: string;
      apply_email?: string;
      contact_phone?: string;
      skills_required?: string[];
      employment_type?: string;
      work_arrangement?: string;
      closing_date?: string;
    },
  ) =>
    apiFetch<EmployerJobRow>("/employers/jobs", {
      method: "POST",
      token,
      body,
    }),

  jobCheckout: (token: string, jobId: string) =>
    apiFetch<EmployerJobCheckout>(`/employers/jobs/${jobId}/checkout`, {
      method: "POST",
      token,
    }),

  verifyJobPayment: (token: string, jobId: string, body: { reference: string }) =>
    apiFetch<{ status: string; job_id: string; reference: string; message: string }>(
      `/employers/jobs/${jobId}/verify-payment`,
      { method: "POST", token, body },
    ),

  shortlistCredits: (token: string) =>
    apiFetch<EmployerShortlistCredits>("/employers/me/shortlist-credits", { token }),

  shortlistCheckout: (token: string) =>
    apiFetch<EmployerShortlistCheckout>("/employers/me/shortlist-credits/checkout", {
      method: "POST",
      token,
    }),

  verifyShortlistPayment: (token: string, body: { reference: string }) =>
    apiFetch<{
      status: string;
      reference: string;
      credits_added: number;
      credits_balance: number;
      message: string;
    }>("/employers/me/shortlist-credits/verify-payment", {
      method: "POST",
      token,
      body,
    }),

  jobShortlist: (token: string, jobId: string) =>
    apiFetch<JobShortlist>("/employers/jobs/" + jobId + "/shortlist", { token }),

  unlockShortlistCandidate: (token: string, jobId: string, candidateId: string) =>
    apiFetch<UnlockShortlistResult>(
      `/employers/jobs/${jobId}/shortlist/${candidateId}/unlock`,
      { method: "POST", token },
    ),
};

// ── Training institutions (skills pipeline) ──
export interface InstitutionSummary {
  id: string;
  name: string;
  slug: string;
  institution_type: string;
  province?: string | null;
  is_active: boolean;
}

export interface InstitutionCohort {
  id: string;
  institution_id: string;
  name: string;
  label?: string | null;
  program_type?: string | null;
  graduation_date?: string | null;
  status: string;
  expected_headcount?: number | null;
}

// @openapi InstitutionMeResponse
export interface InstitutionMe {
  institution: InstitutionSummary;
  my_role: string;
  cohorts: InstitutionCohort[];
}

export interface CohortAnalytics {
  cohort_id: string;
  cohort_name: string;
  total_students: number;
  active_students: number;
  graduated_students: number;
  invited_students: number;
  cv_uploaded: number;
  first_match: number;
  applied: number;
  placed: number;
  placement_rate: number | null;
  apprenticeship_placed: number;
  internship_placed: number;
}

export const institution = {
  me: (token: string) => apiFetch<InstitutionMe>("/institutions/me", { token }),
  cohortAnalytics: (token: string, cohortId: string) =>
    apiFetch<CohortAnalytics>(`/institutions/me/cohorts/${cohortId}/analytics`, { token }),
};

// ── Boosters ──
export interface BoosterEntitlement {
  id: string;
  user_id: string;
  booster_sku: string;
  status: "pending" | "paid" | "consumed";
  payment_id: string;
  consumed_at?: string;
}

export const boosters = {
  list: (token: string) => apiFetch<BoosterEntitlement[]>("/boosters", { token }),
  purchase: (token: string, sku: string) =>
    apiFetch<{ message: string; transaction_id: string; reference: string; amount_ngwee: number }>(
      "/boosters/purchase",
      { method: "POST", token, body: JSON.stringify({ sku }) },
    ),
  consume: (token: string, id: string, target_id?: string) =>
    apiFetch<{ message: string }>("/boosters/" + id + "/consume", {
      method: "POST",
      token,
      body: JSON.stringify({ target_id }),
    }),
};

// ── Government Skills Pipeline (Institutions & Cohorts) ──

export type InstitutionType =
  | "teveta"
  | "technical_college"
  | "trade_school"
  | "youth_resource_centre"
  | "government_program"
  | "nap_apprenticeship";

export interface TrainingInstitution {
  id: string;
  name: string;
  slug: string;
  institution_type: InstitutionType;
  province?: string | null;
  district?: string | null;
  programs: string[];
  is_verified: boolean;
}

export interface InstitutionDashboardStats {
  institution_id: string;
  institution_name: string;
  total_students: number;
  placement_rate_pct: number;
  matched_count: number;
  placed_count: number;
  employed_count: number;
  pending_count: number;
  avg_time_to_placement_days?: number | null;
  top_trades: Array<{ name: string; count: number }>;
  sector_demand: Array<{ name: string; count: number }>;
}

export interface InstitutionCohort {
  id: string;
  institution_id: string;
  name: string;
  program_name?: string | null;
  graduation_year?: number | null;
  expected_size?: number | null;
  status: string;
  member_count: number;
}

export interface CohortImportResult {
  import_id: string;
  cohort_id: string;
  status: string;
  row_count: number;
  processed_count: number;
  error_count: number;
  errors: string[];
}

export const institutionsApi = {
  list: (params?: { institution_type?: InstitutionType; province?: string; verified_only?: boolean }) => {
    const q = new URLSearchParams();
    if (params?.institution_type) q.set("institution_type", params.institution_type);
    if (params?.province) q.set("province", params.province);
    if (params?.verified_only) q.set("verified_only", "true");
    const qs = q.toString();
    return apiFetch<{ items: TrainingInstitution[]; total: number }>(
      `/institutions${qs ? `?${qs}` : ""}`,
    );
  },

  dashboard: (token: string) =>
    apiFetch<InstitutionDashboardStats>("/institutions/me/dashboard", { token }),

  cohorts: (token: string) =>
    apiFetch<InstitutionCohort[]>("/institutions/me/cohorts", { token }),

  createCohort: (
    token: string,
    body: { name: string; program_name?: string; graduation_year?: number; expected_size?: number },
  ) =>
    apiFetch<InstitutionCohort>("/institutions/me/cohorts", {
      method: "POST",
      token,
      body,
    }),

  importCohortCsv: (token: string, cohortId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<CohortImportResult>(`/institutions/me/cohorts/${cohortId}/import`, {
      method: "POST",
      token,
      body: form,
    });
  },

  onboardCohort: (token: string, cohortId: string) =>
    apiFetch<{ processed: number; errors: string[] }>(
      `/institutions/me/cohorts/${cohortId}/onboard`,
      { method: "POST", token },
    ),
};

export const apprenticeshipsApi = {
  list: (params?: { location?: string; employment_type?: string; offset?: number; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.location) q.set("location", params.location);
    if (params?.employment_type) q.set("employment_type", params.employment_type);
    if (params?.offset != null) q.set("offset", String(params.offset));
    if (params?.limit != null) q.set("limit", String(params.limit));
    const qs = q.toString();
    return apiFetch<{ items: Array<Record<string, unknown>>; next_offset?: number | null; total?: number | null }>(
      `/apprenticeships${qs ? `?${qs}` : ""}`,
    );
  },
};


export interface AdminContentPost {
  id: string;
  kind: string;
  platform: string;
  title: string | null;
  body: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface AdminSocialIntegration {
  provider: string;
  enabled: boolean;
  model?: string;
  configured_keys: Record<string, boolean>;
}

export interface AdminChannelPublishLogRow {
  id?: string;
  created_at?: string;
  [key: string]: unknown;
}

export const adminSocial = {
  listPosts: (
    token: string,
    params?: { limit?: number; kind?: string; platform?: string },
  ) => {
    const q = new URLSearchParams();
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.kind) q.set("kind", params.kind);
    if (params?.platform) q.set("platform", params.platform);
    const qs = q.toString();
    return apiFetch<{ items: AdminContentPost[] }>(
      `/admin/social/content-posts${qs ? `?${qs}` : ""}`,
      { token },
    );
  },
  setReviewStatus: (
    token: string,
    postId: string,
    reviewStatus: "approved" | "skipped" | "pending",
  ) =>
    apiFetch<{ id: string; review_status: string }>(
      `/admin/social/content-posts/${encodeURIComponent(postId)}`,
      {
        method: "PATCH",
        token,
        body: JSON.stringify({ review_status: reviewStatus }),
      },
    ),
  publishToChannel: (token: string, postId: string) =>
    apiFetch<{ id: string; result: Record<string, unknown> }>(
      `/admin/social/content-posts/${encodeURIComponent(postId)}/publish-channel`,
      { method: "POST", token },
    ),
  repostChannel: (token: string, limit = 20) =>
    apiFetch<{ published: number; skipped: number; failed: number }>(
      `/admin/social/repost-channel?limit=${limit}`,
      { method: "POST", token },
    ),
  publishLog: (token: string, limit = 50) =>
    apiFetch<{ items: AdminChannelPublishLogRow[] }>(
      `/admin/social/publish-log?limit=${limit}`,
      { token },
    ),
  integrations: (token: string) =>
    apiFetch<{ integrations: AdminSocialIntegration[] }>(
      "/admin/social/integrations",
      { token },
    ),
  generateAsset: (token: string, postId: string) =>
    apiFetch<{ id: string; asset: Record<string, unknown> }>(
      `/admin/social/content-posts/${encodeURIComponent(postId)}/generate-asset`,
      { method: "POST", token },
    ),
};
