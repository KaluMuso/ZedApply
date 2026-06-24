import { test, expect } from "@playwright/test";
import path from "node:path";
import {
  createDefaultMockState,
  installMockApi,
} from "./fixtures/mock-api";

test.describe.configure({ mode: "serial" });

test.describe("Zed Apply smoke journey", () => {
  test("register → upload CV → matches → subscribe → notifications", async ({ page }) => {
    const state = createDefaultMockState();
    await installMockApi(page, state);

    // ── 1. Register (phone OTP) ───────────────────────────────────────────
    await page.goto("/auth?next=/profile");

    await page.getByLabel("Your name").fill("Chanda Mwape");
    await page.getByLabel("Phone number").fill("971234567");
    await page.getByLabel("Email address").fill("chanda@example.com");
    await page.getByRole("checkbox", { name: /terms/i }).check();
    await page.getByRole("button", { name: /send code/i }).click();

    await expect(page.getByRole("heading", { name: /enter the code/i })).toBeVisible();

    const firstOtp = page.getByTestId("otp-box-0");
    await firstOtp.click();
    await firstOtp.evaluate((el) => {
      const dt = new DataTransfer();
      dt.setData("text", "123456");
      el.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, clipboardData: dt }));
    });

    await page.waitForURL(/\/profile/, { timeout: 20_000 });

    // ── 2. Upload CV ──────────────────────────────────────────────────────
    await expect(page.getByText("Upload your CV")).toBeVisible();

    const cvPath = path.join(__dirname, "fixtures", "sample-cv.pdf");
    await page.locator('input[type="file"]').setInputFiles(cvPath);

    await expect(page.getByText(/cv uploaded! 2 skills extracted/i)).toBeVisible({
      timeout: 15_000,
    });

    // ── 3. Receive matches ──────────────────────────────────────────────────
    await page.goto("/matches");
    await expect(page.getByText("Software Engineer")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("ACME Zambia")).toBeVisible();

    // ── 4. Purchase subscription (Lenco mocked) ───────────────────────────
    await page.goto("/pricing");
    await expect(page.getByRole("heading", { name: /simple,/i })).toBeVisible();

    const upgradeBtn = page.getByRole("button", { name: /upgrade to starter/i });
    await expect(upgradeBtn).toBeEnabled({ timeout: 15_000 });
    await upgradeBtn.click();

    await expect(page.getByText(/payment confirmed/i)).toBeVisible({ timeout: 15_000 });
    await page.waitForURL(/\/matches/, { timeout: 15_000 });

    expect(state.tier).toBe("starter");

    // ── 5. Notification preferences ─────────────────────────────────────────
    await page.goto("/settings/notifications");
    await expect(page.getByRole("heading", { name: /^notifications$/i })).toBeVisible();

    const bothChannelsLabel = page.locator("label").filter({ hasText: "Email and WhatsApp" });
    await bothChannelsLabel.scrollIntoViewIfNeeded();
    await bothChannelsLabel.click();

    await expect(page.getByText(/notification preference saved/i)).toBeVisible({
      timeout: 10_000,
    });
    expect(state.preferredNotificationChannel).toBe("both");

    const autoMatchToggle = page
      .getByText("Scheduled auto-match")
      .locator("xpath=ancestor::div[contains(@class,'card')]")
      .getByRole("checkbox");
    await autoMatchToggle.scrollIntoViewIfNeeded();
    await autoMatchToggle.click();
    await expect(page.getByText(/auto-match disabled/i)).toBeVisible({ timeout: 10_000 });
    expect(state.autoMatchEnabled).toBe(false);
  });
});
