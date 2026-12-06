import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardPage } from "@/pages/DashboardPage";

const mockApiRequest = vi.fn();

vi.mock("@/lib/api", () => ({
  apiRequest: (...args: unknown[]) => mockApiRequest(...args),
  ApiClientError: class extends Error {
    constructor(msg: string) {
      super(msg);
    }
  },
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    session: { access_token: "tok" },
    authContext: {
      user_id: "c1",
      role: "customer",
      display_name: "Karthik",
      preferred_language: "en",
      onboarding_completed: true,
    },
    isOffline: false,
    signOut: vi.fn(),
  }),
}));

describe("Motor Claims Customer Dashboard Integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockApiRequest.mockResolvedValue({
      summary_stats: {
        active_policy_count: 1,
        vehicle_count: 1,
        total_claim_count: 1,
        pending_claim_count: 1,
      },
      account_overview: {
        display_name: "Karthik",
        email_verified: true,
        phone_verified: true,
        mfa_enrolled: false,
        profile_completion: { completed_fields: 8, total_fields: 8, percentage: 100, missing_fields: [] },
      },
      active_policies: [],
      renewal_reminders: [],
      recent_activities: [],
      quick_actions: [],
      notifications_preview: { unread_count: 0, items: [] },
      section_states: {
        summary_stats: "ok",
        active_policies: "ok",
        renewal_reminders: "ok",
        recent_activities: "ok",
        notifications_preview: "ok",
      },
      section_errors: {},
    });
  });

  it("displays Motor Insurance Claims section with Report a New Claim CTA and all 6 links", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Motor Insurance Claims")).toBeInTheDocument();
    });

    expect(screen.getAllByRole("link", { name: "Report a New Claim" })[0]).toHaveAttribute("href", "/claims/new");
    expect(screen.getAllByRole("link", { name: "My Motor Policies" })[0]).toHaveAttribute("href", "/policies");
    expect(screen.getAllByRole("link", { name: "My Vehicles" }).some((el) => el.getAttribute("href") === "/vehicles")).toBe(true);
    expect(screen.getAllByRole("link", { name: "Submit a Claim" }).some((el) => el.getAttribute("href") === "/claims/new")).toBe(true);
    expect(screen.getAllByRole("link", { name: "My Claims" }).some((el) => el.getAttribute("href") === "/claims")).toBe(true);
    expect(screen.getAllByRole("link", { name: "Claim Documents" })[0]).toHaveAttribute("href", "/documents");
    expect(screen.getAllByRole("link", { name: "Claim Status" }).some((el) => el.getAttribute("href") === "/claims?view=status")).toBe(true);
  });
});
