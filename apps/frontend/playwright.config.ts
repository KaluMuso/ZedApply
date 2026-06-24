import { defineConfig, devices } from "@playwright/test";

const PORT = process.env.PLAYWRIGHT_PORT ?? "3000";
const baseURL = `http://127.0.0.1:${PORT}`;

/**
 * E2E runs against a production Next build with a same-origin mocked API
 * (`NEXT_PUBLIC_API_URL=/api/v1`) so CSP `connect-src 'self'` allows fetches
 * without a live backend.
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    baseURL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    serviceWorkers: "block",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npm run start -- -p ${PORT}`,
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      ...process.env,
      NEXT_PUBLIC_API_URL: "/api/v1",
      NEXT_PUBLIC_LENCO_PUBLIC_KEY: "pk_test_e2e",
      NEXT_PUBLIC_LENCO_WIDGET_URL: "https://pay.sandbox.lenco.co/js/v1/inline.js",
    },
  },
});
