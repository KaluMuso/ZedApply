import type { Page, Route } from "@playwright/test";

export const E2E_USER_ID = "e2e-user-001";
export const E2E_TOKEN = "e2e-test-jwt";
export const E2E_PHONE = "+260971234567";

export type MockTier = "free" | "starter" | "professional" | "super_standard";

export interface MockApiState {
  cvUploaded: boolean;
  tier: MockTier;
  preferredNotificationChannel: "email" | "whatsapp" | "both";
  autoMatchEnabled: boolean;
  alertFrequency: "daily" | "weekly" | "muted";
}

export function createDefaultMockState(): MockApiState {
  return {
    cvUploaded: false,
    tier: "free",
    preferredNotificationChannel: "email",
    autoMatchEnabled: true,
    alertFrequency: "daily",
  };
}

const MATCH_ROW = {
  id: "m-e2e-1",
  score: 85,
  vector_score: 80,
  skill_score: 90,
  bonus_score: 5,
  matched_skills: ["python"],
  missing_skills: [],
  explanation: null,
  created_at: "2026-06-24T10:00:00Z",
  job: {
    id: "j-e2e-1",
    title: "Software Engineer",
    company: "ACME Zambia",
    location: "Lusaka",
    closing_date: null,
    apply_url: "https://example.com/apply",
    apply_email: null,
    source_url: null,
  },
};

const TIER_ROWS = [
  {
    tier: "free",
    display_name: "Free",
    price_ngwee: 0,
    matches_limit: 10,
    sort_order: 0,
    billing_period_days: 30,
    promotion_active: null,
    checkout_price_ngwee: null,
  },
  {
    tier: "starter",
    display_name: "Starter",
    price_ngwee: 12500,
    matches_limit: 50,
    sort_order: 1,
    billing_period_days: 30,
    promotion_active: true,
    checkout_price_ngwee: 6250,
  },
  {
    tier: "professional",
    display_name: "Professional",
    price_ngwee: 25000,
    matches_limit: 125,
    sort_order: 2,
    billing_period_days: 30,
    promotion_active: false,
    checkout_price_ngwee: null,
  },
  {
    tier: "super_standard",
    display_name: "Super Standard",
    price_ngwee: 50000,
    matches_limit: 99999,
    sort_order: 3,
    billing_period_days: 30,
    promotion_active: false,
    checkout_price_ngwee: null,
  },
];

function apiPath(url: string): string | null {
  const parsed = new URL(url);
  const match = parsed.pathname.match(/\/api\/v1(\/.*)?$/);
  if (!match) return null;
  return match[1] || "/";
}

function json(route: Route, body: unknown, status = 200): Promise<void> {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

function matchesPayload(state: MockApiState) {
  const limit =
    state.tier === "free" ? 10 : state.tier === "starter" ? 50 : state.tier === "professional" ? 125 : 99999;
  const unlimited = state.tier === "super_standard";
  return {
    matches: state.cvUploaded ? [MATCH_ROW] : [],
    remaining_quota: unlimited ? 99999 : limit - 1,
    matches_used: state.cvUploaded ? 1 : 0,
    matches_limit: unlimited ? 99999 : limit,
    matches_unlimited: unlimited,
    from_cache: false,
    last_batch_run_at: state.cvUploaded ? "2026-06-24T09:00:00Z" : null,
    refresh_computing: false,
  };
}

function profilePayload(state: MockApiState) {
  return {
    id: E2E_USER_ID,
    phone: E2E_PHONE,
    full_name: "Chanda Mwape",
    email: "chanda@example.com",
    skills: state.cvUploaded ? ["python", "sql"] : [],
    cv_uploaded: state.cvUploaded,
    subscription_tier: state.tier,
  };
}

function userPreferencesPayload(state: MockApiState) {
  const paid = state.tier !== "free";
  return {
    whatsapp_number: E2E_PHONE,
    location: "Lusaka",
    currency: "ZMW",
    alert_frequency: state.alertFrequency,
    whatsapp_verified: true,
    preferred_notification_channel: state.preferredNotificationChannel,
    whatsapp_digest_available: paid,
    quiet_hours_start: "20:00",
    quiet_hours_end: "07:00",
    profile_visible_to_employers: true,
    hidden_employer_name: null,
    notify_product_updates: false,
    display_timezone: "Africa/Lusaka",
  };
}

function subscriptionPayload(state: MockApiState) {
  const limit =
    state.tier === "free" ? 10 : state.tier === "starter" ? 50 : state.tier === "professional" ? 125 : 99999;
  const unlimited = state.tier === "super_standard";
  return {
    tier: state.tier,
    status: "active",
    matches_used: state.cvUploaded ? 1 : 0,
    matches_limit: unlimited ? 99999 : limit,
    matches_unlimited: unlimited,
    remaining_quota: unlimited ? 99999 : limit - 1,
  };
}

async function handleApiRoute(route: Route, state: MockApiState): Promise<void> {
  const path = apiPath(route.request().url());
  if (!path) {
    await route.continue();
    return;
  }

  const method = route.request().method();

  if (path === "/auth/login" && method === "POST") {
    await json(route, { detail: "OTP required" }, 401);
    return;
  }

  if (path === "/auth/otp/request" && method === "POST") {
    await json(route, { tier: "free", default_channel: "email" });
    return;
  }

  if (path === "/auth/otp/verify" && method === "POST") {
    await json(route, {
      access_token: E2E_TOKEN,
      refresh_token: "e2e-refresh",
      user_id: E2E_USER_ID,
      device_token: null,
      trusted_device_login: false,
    });
    return;
  }

  if (path === "/auth/refresh" && method === "POST") {
    await json(route, {
      access_token: E2E_TOKEN,
      refresh_token: "e2e-refresh",
      user_id: E2E_USER_ID,
    });
    return;
  }

  if (path === "/profile" && method === "GET") {
    await json(route, profilePayload(state));
    return;
  }

  if (path === "/cv/upload" && method === "POST") {
    state.cvUploaded = true;
    await json(route, {
      cv_id: "cv-e2e-1",
      parsed_skills: ["python", "sql"],
      parsing_confidence: 0.92,
      top_matches: [MATCH_ROW],
    });
    return;
  }

  if (path === "/matches" && method === "GET") {
    await json(route, matchesPayload(state));
    return;
  }

  if (path === "/matches/refresh" && method === "POST") {
    await json(route, matchesPayload(state));
    return;
  }

  if (path === "/subscription" && method === "GET") {
    await json(route, subscriptionPayload(state));
    return;
  }

  if (path === "/subscription/verify-payment" && method === "POST") {
    const body = route.request().postDataJSON() as { tier?: MockTier };
    if (body?.tier) {
      state.tier = body.tier;
    }
    await json(route, { status: "confirmed", tier: state.tier });
    return;
  }

  if (path === "/tiers" && method === "GET") {
    await json(route, { tiers: TIER_ROWS });
    return;
  }

  if (path === "/bwana/public-config" && method === "GET") {
    await json(route, {
      chatbot_display_name: "Bwana",
      support_email: "info@vergeo.company",
      support_phone: E2E_PHONE,
      escalation_sla_hours: 24,
      enable_yearly_pricing: false,
    });
    return;
  }

  if (path === "/preferences" && method === "GET") {
    await json(route, {
      target_roles: ["software engineer"],
      target_roles_source: "user_provided",
      salary_min: null,
      salary_max: null,
      salary_currency: "ZMW",
      salary_frequency: null,
      preferred_work_arrangement: null,
      willing_to_relocate: false,
      acceptable_regions: ["Lusaka"],
      languages: [],
      industries: [],
      extras: {},
      auto_populated_at: null,
      manually_updated_at: null,
    });
    return;
  }

  if (path === "/users/me/saved-jobs" && method === "GET") {
    await json(route, { jobs: [], job_ids: [] });
    return;
  }

  if (path === "/users/me/preferences" && method === "GET") {
    await json(route, userPreferencesPayload(state));
    return;
  }

  if (path === "/users/me/preferences" && method === "PATCH") {
    const body = route.request().postDataJSON() as Record<string, unknown>;
    if (typeof body.preferred_notification_channel === "string") {
      state.preferredNotificationChannel = body.preferred_notification_channel as MockApiState["preferredNotificationChannel"];
    }
    if (typeof body.alert_frequency === "string") {
      state.alertFrequency = body.alert_frequency as MockApiState["alertFrequency"];
    }
    await json(route, userPreferencesPayload(state));
    return;
  }

  if (path === "/users/me/preferences/auto-match" && method === "GET") {
    await json(route, {
      auto_match_enabled: state.autoMatchEnabled,
      notification_channels: { whatsapp: true, email: true },
    });
    return;
  }

  if (path === "/users/me/preferences/auto-match" && method === "PATCH") {
    const body = route.request().postDataJSON() as { auto_match_enabled?: boolean };
    if (typeof body.auto_match_enabled === "boolean") {
      state.autoMatchEnabled = body.auto_match_enabled;
    }
    await json(route, {
      auto_match_enabled: state.autoMatchEnabled,
      notification_channels: { whatsapp: true, email: true },
    });
    return;
  }

  await json(route, { detail: `E2E mock: unhandled ${method} ${path}` }, 501);
}

/** Install same-origin API mocks and a stub Lenco widget (no external payment network). */
export async function installMockApi(page: Page, state: MockApiState): Promise<void> {
  await page.addInitScript(() => {
    window.LencoPay = {
      getPaid: (options: {
        reference: string;
        onSuccess?: (response: { reference: string }) => void;
        onClose?: () => void;
      }) => {
        window.setTimeout(() => {
          options.onSuccess?.({ reference: options.reference });
        }, 50);
      },
    };
  });

  await page.route(/lenco\.co/i, (route) => route.abort());
  await page.route("**/api/v1/**", (route) => handleApiRoute(route, state));
}
