import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PhoneVerificationCard } from "@/components/PhoneVerificationCard";
import { AuthProvider } from "@/contexts/AuthContext";
import { MfaChallengePage } from "@/pages/MfaChallengePage";

const mockAuth = {
  getSession: vi.fn().mockResolvedValue({
    data: { session: { access_token: "test-jwt", user: { id: "u1", email: "a@b.com" } } },
  }),
  onAuthStateChange: vi.fn().mockReturnValue({
    data: { subscription: { unsubscribe: vi.fn() } },
  }),
  updateUser: vi.fn(),
  verifyOtp: vi.fn(),
  refreshSession: vi.fn().mockResolvedValue({ data: { session: { access_token: "test-jwt" } } }),
  mfa: {
    getAuthenticatorAssuranceLevel: vi.fn().mockResolvedValue({
      data: { currentLevel: "aal1", nextLevel: "aal1" },
    }),
    listFactors: vi.fn().mockResolvedValue({
      data: { totp: [{ id: "fac-1", status: "verified", friendly_name: "Phone" }] },
      error: null,
    }),
    challenge: vi.fn().mockResolvedValue({ data: { id: "ch-1" }, error: null }),
    verify: vi.fn(),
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

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    apiRequest: vi.fn().mockResolvedValue({
      user_id: "u1",
      email: "a@b.com",
      email_verified: true,
      phone_verified: false,
      role: "customer",
      account_status: "active",
      aal: "aal1",
      onboarding_step: 2,
      onboarding_completed: false,
      preferred_language: "en",
      display_name: "Karthik",
    }),
  };
});

function renderWrapped(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("Phone verification and MFA challenge UI", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("sends and verifies phone OTP via Supabase updateUser + verifyOtp", async () => {
    const user = userEvent.setup();
    mockAuth.updateUser.mockResolvedValue({ data: {}, error: null });
    mockAuth.verifyOtp.mockResolvedValue({ data: {}, error: null });
    const onVerified = vi.fn();

    renderWrapped(<PhoneVerificationCard onVerified={onVerified} />);

    await user.type(screen.getByLabelText(/mobile number/i), "9876543210");
    await user.click(screen.getByRole("button", { name: /send otp/i }));

    expect(mockAuth.updateUser).toHaveBeenCalledWith({ phone: "+919876543210" });
    expect(await screen.findByLabelText(/6-digit sms code/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/6-digit sms code/i), "123456");
    await user.click(screen.getByRole("button", { name: /verify mobile code/i }));

    await waitFor(() => {
      expect(mockAuth.verifyOtp).toHaveBeenCalledWith({
        phone: "+919876543210",
        token: "123456",
        type: "phone_change",
      });
      expect(onVerified).toHaveBeenCalledWith("+919876543210");
    });
  });

  it("shows error when invalid TOTP code is submitted during MFA challenge", async () => {
    const user = userEvent.setup();
    mockAuth.mfa.verify.mockResolvedValue({ data: null, error: { message: "Invalid TOTP" } });

    renderWrapped(<MfaChallengePage />);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /verify & continue/i })).not.toBeDisabled()
    );

    await user.type(screen.getByLabelText(/authenticator code/i), "000000");
    await user.click(screen.getByRole("button", { name: /verify & continue/i }));

    expect(
      await screen.findByText(/invalid or expired authenticator code/i)
    ).toBeInTheDocument();
  });
});
