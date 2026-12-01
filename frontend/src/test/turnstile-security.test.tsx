import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/contexts/AuthContext";
import { LoginPage } from "@/pages/LoginPage";

const mockAuth = {
  getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
  onAuthStateChange: vi.fn().mockReturnValue({
    data: { subscription: { unsubscribe: vi.fn() } },
  }),
  signInWithPassword: vi.fn(),
  signInWithOAuth: vi.fn(),
  signInWithOtp: vi.fn(),
  signOut: vi.fn().mockResolvedValue({}),
  mfa: {
    getAuthenticatorAssuranceLevel: vi.fn().mockResolvedValue({
      data: { currentLevel: "aal1", nextLevel: "aal1" },
    }),
  },
};

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({ auth: mockAuth }),
  signInWithGoogle: vi.fn(),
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
    maplibreStyleUrl: "https://tiles.openfreemap.org/styles/liberty",
    turnstileSiteKey: "0x4AAAAAAGayo2VJzJpODy41",
  },
  isSupabaseConfigured: () => true,
}));

const mockReset = vi.fn();

vi.mock("@marsidev/react-turnstile", async () => {
  const React = await import("react");
  return {
    Turnstile: React.forwardRef(function MockTurnstile(
      props: {
        onSuccess?: (token: string) => void;
        onExpire?: () => void;
        onError?: (errorCode?: string) => void;
      },
      ref: React.Ref<{ reset: () => void }>
    ) {
      React.useImperativeHandle(ref, () => ({ reset: mockReset }));
      return (
        <div data-testid="turnstile-widget">
          <button type="button" onClick={() => props.onSuccess?.("cf-turnstile-token-123")}>
            Solve Turnstile
          </button>
          <button type="button" onClick={() => props.onExpire?.()}>
            Expire Turnstile
          </button>
          <button type="button" onClick={() => props.onError?.("110200")}>
            Domain Error Turnstile
          </button>
          <button type="button" onClick={() => props.onError?.("script-error")}>
            Error Turnstile
          </button>
        </div>
      );
    }),
  };
});

function renderLogin() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter initialEntries={["/login"]}>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("Cloudflare Turnstile Frontend Integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("blocks login without token, passes captchaToken on success, and resets widget", async () => {
    const user = userEvent.setup();
    mockAuth.signInWithPassword.mockResolvedValue({
      data: { session: null, user: null },
      error: { message: "Invalid login credentials" },
    });

    renderLogin();
    await user.type(screen.getByLabelText(/email address/i), "karthik@example.com");
    await user.type(screen.getByLabelText(/^password$/i), "StrongPass123!");
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(
      await screen.findByText(/please complete the security verification before signing in/i)
    ).toBeInTheDocument();
    expect(mockAuth.signInWithPassword).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /solve turnstile/i }));
    await user.click(screen.getByRole("button", { name: /^sign in$/i }));

    expect(mockAuth.signInWithPassword).toHaveBeenCalledWith({
      email: "karthik@example.com",
      password: "StrongPass123!",
      options: { captchaToken: "cf-turnstile-token-123" },
    });
    expect(mockReset).toHaveBeenCalled();
  });

  it("shows accessible error and retry on expiration or widget error", async () => {
    const user = userEvent.setup();
    renderLogin();

    await user.click(screen.getByRole("button", { name: /expire turnstile/i }));
    expect(await screen.findByText(/security check expired/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /domain error turnstile/i }));
    expect(await screen.findByText(/110200/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^error turnstile$/i }));
    expect(await screen.findByText(/security verification could not load/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /retry verification/i }));
    expect(screen.queryByText(/security verification could not load/i)).not.toBeInTheDocument();
  });
});
