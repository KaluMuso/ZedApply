import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { PushDeviceCard } from "../PushDeviceCard";

vi.mock("@/lib/auth", () => ({
  useAuth: () => ({ token: "tok" }),
}));

vi.mock("@/lib/toast", () => ({
  notify: {
    error: vi.fn(),
    custom: { success: vi.fn() },
  },
}));

vi.mock("@/lib/pushNotifications", () => ({
  requestPushPermissionAndSubscribe: vi.fn(),
  subscribeToWebPush: vi.fn(),
}));

function stubEnvironment(permission: string, subscribed: boolean | null) {
  vi.stubGlobal("Notification", { permission });
  vi.stubGlobal("navigator", {
    serviceWorker: {
      getRegistration: vi.fn().mockResolvedValue(
        subscribed === null
          ? undefined
          : {
              pushManager: {
                getSubscription: vi
                  .fn()
                  .mockResolvedValue(subscribed ? { endpoint: "x" } : null),
              },
            },
      ),
    },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("PushDeviceCard", () => {
  it("offers enable button when permission is undecided", async () => {
    stubEnvironment("default", null);
    render(<PushDeviceCard />);
    expect(
      await screen.findByRole("button", { name: /enable on this device/i }),
    ).toBeInTheDocument();
  });

  it("shows enabled state when permission granted and subscribed", async () => {
    stubEnvironment("granted", true);
    render(<PushDeviceCard />);
    await waitFor(() => {
      expect(
        screen.getByText(/push alerts are on for this device/i),
      ).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("button", { name: /enable on this device/i }),
    ).not.toBeInTheDocument();
  });

  it("offers enable when permission granted but device not subscribed", async () => {
    stubEnvironment("granted", false);
    render(<PushDeviceCard />);
    expect(
      await screen.findByRole("button", { name: /enable on this device/i }),
    ).toBeInTheDocument();
  });

  it("explains browser-blocked state without a button", async () => {
    stubEnvironment("denied", null);
    render(<PushDeviceCard />);
    await waitFor(() => {
      expect(
        screen.getByText(/notifications are blocked for this site/i),
      ).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("button", { name: /enable on this device/i }),
    ).not.toBeInTheDocument();
  });
});
