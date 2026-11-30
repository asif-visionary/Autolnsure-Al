import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/contexts/AuthContext";
import { PolicyLinksPage } from "@/pages/PolicyLinksPage";

const mockAuth = {
  getSession: vi.fn().mockResolvedValue({
    data: { session: { access_token: "test-jwt", user: { id: "u1", email: "a@b.com" } } },
  }),
  onAuthStateChange: vi.fn().mockReturnValue({
    data: { subscription: { unsubscribe: vi.fn() } },
  }),
  mfa: {
    getAuthenticatorAssuranceLevel: vi.fn().mockResolvedValue({
      data: { currentLevel: "aal1", nextLevel: "aal1" },
    }),
  },
};

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({ auth: mockAuth }),
}));

vi.mock("@/lib/env", () => ({
  env: {
    supabaseUrl: "https://test-proj.supabase.co",
    supabasePublishableKey: "sb_publishable_test_key",
    apiBaseUrl: "http://localhost:8000/api/v1",
    appUrl: "http://localhost:5173",
    enableGoogleOAuth: true,
    enableGitHubOAuth: true,
    enableMicrosoftOAuth: false,
    enableIdentityLinking: false,
  },
  isSupabaseConfigured: () => true,
}));

const apiMock = vi.fn();
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    apiRequest: (...args: unknown[]) => apiMock(...args),
  };
});

describe("PolicyLinksPage UI states", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMock.mockImplementation((path: string) => {
      if (path === "/auth/session-sync") {
        return Promise.resolve({
          user_id: "u1",
          email: "a@b.com",
          email_verified: true,
          phone_verified: true,
          role: "customer",
          account_status: "active",
          aal: "aal1",
          onboarding_step: 5,
          onboarding_completed: true,
          preferred_language: "en",
          display_name: "Karthik",
        });
      }
      if (path === "/customer/policy-links") {
        return Promise.resolve({
          total_items: 1,
          items: [
            {
              id: "req-1",
              provider: "ICICI Lombard",
              policy_number_masked: "****9999",
              vehicle_registration_normalized: "TN09AB1234",
              verification_status: "provider_unavailable",
              attempt_count: 1,
              requested_at: "2026-11-30T05:00:00Z",
              verified_at: null,
              failure_category: "INSURER_INTEGRATION_NOT_CONFIGURED",
              provider_summary_json: {
                is_sandbox_fixture: false,
                provider_message: "Automated insurer verification is not configured yet.",
              },
              message: "Automated insurer verification is not configured yet.",
            },
          ],
        });
      }
      return Promise.resolve({});
    });
  });

  it("displays insurer integration pending status honestly without faking verified status", async () => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: 0 } },
    });
    const { unmount } = render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <PolicyLinksPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("ICICI Lombard")).toBeInTheDocument();
      expect(screen.getAllByText(/insurer integration pending/i).length).toBeGreaterThan(0);
    });

    // Submit validation check
    const user = userEvent.setup({ delay: null });
    await user.click(screen.getByRole("button", { name: /submit verification request/i }));
    expect(await screen.findByText(/insurer \/ provider name is required/i)).toBeInTheDocument();
    qc.clear();
    unmount();
  });
});
