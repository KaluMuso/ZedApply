import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const mockListPosts = vi.fn();
const mockSetReviewStatus = vi.fn();
const mockPublishToChannel = vi.fn();
const mockRepostChannel = vi.fn();
const mockPublishLog = vi.fn();
const mockIntegrations = vi.fn();
const mockGenerateAsset = vi.fn();

vi.mock("@/lib/api", () => ({
  adminSocial: {
    listPosts: (...args: unknown[]) => mockListPosts(...args),
    setReviewStatus: (...args: unknown[]) => mockSetReviewStatus(...args),
    publishToChannel: (...args: unknown[]) => mockPublishToChannel(...args),
    repostChannel: (...args: unknown[]) => mockRepostChannel(...args),
    publishLog: (...args: unknown[]) => mockPublishLog(...args),
    integrations: (...args: unknown[]) => mockIntegrations(...args),
    generateAsset: (...args: unknown[]) => mockGenerateAsset(...args),
  },
}));

vi.mock("@/lib/toast", () => ({
  notify: { error: vi.fn(), success: vi.fn() },
}));

import { SocialTab } from "../SocialTab";

const posts = [
  {
    id: "p1",
    kind: "cv_tip",
    platform: "internal",
    title: "Cv Tip",
    body: "Keep your CV to two pages.",
    metadata: {},
    created_at: new Date().toISOString(),
  },
  {
    id: "p2",
    kind: "reel_script",
    platform: "internal",
    title: "Reel Script",
    body: "Hook: your CV has 6 seconds.",
    metadata: {
      review_status: "approved",
      channel_published_at: new Date().toISOString(),
    },
    created_at: new Date().toISOString(),
  },
];

describe("SocialTab", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockListPosts.mockResolvedValue({ items: posts });
    mockPublishLog.mockResolvedValue({ items: [{ id: "log1", created_at: "2026-07-01" }] });
    mockIntegrations.mockResolvedValue({
      integrations: [
        { provider: "canva", enabled: false, configured_keys: { CANVA_API_TOKEN: false } },
        { provider: "seedance", enabled: true, configured_keys: { SEEDANCE_API_KEY: true } },
      ],
    });
    mockSetReviewStatus.mockResolvedValue({ id: "p1", review_status: "approved" });
    mockPublishToChannel.mockResolvedValue({ id: "p1", result: {} });
    mockRepostChannel.mockResolvedValue({ published: 1, skipped: 0, failed: 0 });
    mockGenerateAsset.mockResolvedValue({ id: "p1", asset: { status: "pending" } });
  });

  it("renders queue, integrations, and publish log", async () => {
    render(<SocialTab token="test-token" />);
    expect(await screen.findByText("Keep your CV to two pages.")).toBeInTheDocument();
    expect(screen.getByText("canva")).toBeInTheDocument();
    expect(screen.getByText("Not configured")).toBeInTheDocument();
    expect(screen.getByText("Enabled")).toBeInTheDocument();
    // Already-published post shows the published button state.
    expect(screen.getByRole("button", { name: "Published" })).toBeDisabled();
  });

  it("approves a post", async () => {
    render(<SocialTab token="test-token" />);
    await screen.findByText("Keep your CV to two pages.");
    const approveButtons = screen.getAllByRole("button", { name: "Approve" });
    await userEvent.click(approveButtons[0]);
    await waitFor(() =>
      expect(mockSetReviewStatus).toHaveBeenCalledWith("test-token", "p1", "approved"),
    );
  });

  it("publishes a pending post to the WhatsApp channel", async () => {
    render(<SocialTab token="test-token" />);
    await screen.findByText("Keep your CV to two pages.");
    const publishButton = screen.getByRole("button", { name: "Publish to WhatsApp" });
    await userEvent.click(publishButton);
    await waitFor(() =>
      expect(mockPublishToChannel).toHaveBeenCalledWith("test-token", "p1"),
    );
  });

  it("batch-publishes the queue", async () => {
    render(<SocialTab token="test-token" />);
    await screen.findByText("Keep your CV to two pages.");
    await userEvent.click(screen.getByRole("button", { name: "Publish queued" }));
    await waitFor(() =>
      expect(mockRepostChannel).toHaveBeenCalledWith("test-token"),
    );
  });

  it("requests asset generation", async () => {
    render(<SocialTab token="test-token" />);
    await screen.findByText("Keep your CV to two pages.");
    const generateButtons = screen.getAllByRole("button", { name: "Generate asset" });
    await userEvent.click(generateButtons[0]);
    await waitFor(() =>
      expect(mockGenerateAsset).toHaveBeenCalledWith("test-token", "p1"),
    );
  });
});
