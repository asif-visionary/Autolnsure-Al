import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/contexts/AuthContext";
import { AuthCallbackPage } from "@/pages/AuthCallbackPage";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { LoginPage } from "@/pages/LoginPage";
import { RegisterPage } from "@/pages/RegisterPage";

const mockAuth = {
  getSession: vi.fn().mockResolvedValue({ data: { session: null } }),
  onAuthStateChange: vi.fn().mockReturnValue({
    data: { subscription: { unsubscribe: vi.fn() } },
  }),
  signInWithPassword: vi.fn(),
  signInWithOAuth: vi.fn(),
  signInWithOtp: vi.fn(),
  signUp: vi.fn(),
  resetPasswordForEmail: vi.fn(),
  exchangeCodeForSession: vi.fn(),
  getUser: vi.fn().mockResolvedValue({
    data: {
      user: {
        id: "user-1",
        email: "karthik@example.com",
        app_metadata: { provider: "google" },
        user_metadata: { full_name: "Karthik" },
      },
    },
    error: null,
  }),
  verifyOtp: vi.fn(),
  signOut: vi.fn().mockResolvedValue({}),
  mfa: {
    getAuthenticatorAssuranceLevel: vi.fn().mockResolvedValue({
      data: { currentLevel: "aal1", nextLevel: "aal1" },
    }),
    listFactors: vi.fn().mockResolvedValue({ data: { totp: [] } }),
  },
  getUserIdentities: vi.fn().mockResolvedValue({ data: { identities: [] } }),
};

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({ auth: mockAuth }),
  signInWithGoogle: () =>
    mockAuth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: "http://localhost:5173/auth/callback" },
    }),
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

function renderWithProviders(initialPath: string, ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <MemoryRouter initialEntries={[initialPath]}>{ui}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("Phase 1 Auth UI pages", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockAuth.getSession.mockResolvedValue({ data: { session: null } });
  });

  it("renders Login page with Google & GitHub OAuth and hides unconfigured Microsoft OAuth", async () => {
    renderWithProviders("/login", <LoginPage />);
    expect(await screen.findByRole("button", { name: /continue with google/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /continue with github/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /continue with microsoft/i })).not.toBeInTheDocument();
  });

  it("validates password mismatch on Register page before calling Supabase", async () => {
    const user = userEvent.setup();
    renderWithProviders("/register", <RegisterPage />);

    await user.type(screen.getByLabelText(/full name/i), "Karthik S");
    await user.type(screen.getByLabelText(/email address/i), "karthik@example.com");
    await user.type(screen.getByLabelText(/mobile number/i), "9876543210");
    await user.type(screen.getByLabelText(/^password$/i), "StrongPassword!123");
    await user.type(screen.getByLabelText(/confirm password/i), "DifferentPass!123");
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: /create account/i }));

    expect(await screen.findByText(/passwords do not match/i)).toBeInTheDocument();
    expect(mockAuth.signUp).not.toHaveBeenCalled();
  });

  it("shows generic anti-enumeration confirmation on Forgot Password", async () => {
    const user = userEvent.setup();
    mockAuth.resetPasswordForEmail.mockResolvedValue({ error: null });
    renderWithProviders("/forgot-password", <ForgotPasswordPage />);

    await user.type(screen.getByLabelText(/email address/i), "unknown@example.com");
    await user.click(screen.getByRole("button", { name: /send reset link/i }));

    expect(
      await screen.findByText(/if an autoinsure ai account matches that email/i)
    ).toBeInTheDocument();
  });

  it("handles denied OAuth consent on /auth/callback cleanly", async () => {
    renderWithProviders(
      "/auth/callback?error=access_denied&error_description=User+cancelled+login",
      <Routes>
        <Route path="/auth/callback" element={<AuthCallbackPage />} />
      </Routes>
    );
    await waitFor(() => {
      expect(screen.getByText(/authentication could not complete/i)).toBeInTheDocument();
      expect(screen.getByText(/user cancelled login/i)).toBeInTheDocument();
    });
  });

  it("supports magic-link sign-in request with generic anti-enumeration notice", async () => {
    const user = userEvent.setup();
    mockAuth.signInWithOtp.mockResolvedValue({ error: null });
    renderWithProviders("/login", <LoginPage />);

    await user.click(screen.getByRole("button", { name: /one-time email link/i }));
    await user.type(screen.getByLabelText(/one-time sign-in email/i), "karthik@example.com");
    await user.click(screen.getByRole("button", { name: /send link/i }));

    expect(
      await screen.findByText(/if an eligible account exists, a one-time sign-in link has been sent/i)
    ).toBeInTheDocument();
    expect(mockAuth.signInWithOtp).toHaveBeenCalled();
  });

  it("initiates Google OAuth via Continue with Google and handles errors cleanly", async () => {
    const user = userEvent.setup();
    mockAuth.signInWithOAuth.mockResolvedValueOnce({
      data: { provider: "google", url: "https://accounts.google.com/o/oauth2/auth" },
      error: null,
    });
    renderWithProviders("/login", <LoginPage />);

    const googleBtn = screen.getByRole("button", { name: /continue with google/i });
    await user.click(googleBtn);

    expect(mockAuth.signInWithOAuth).toHaveBeenCalledWith({
      provider: "google",
      options: { redirectTo: "http://localhost:5173/auth/callback" },
    });
    expect(screen.getByRole("button", { name: /redirecting to google/i })).toBeDisabled();
  });

  it("displays accessible error message when Google OAuth fails to start", async () => {
    const user = userEvent.setup();
    mockAuth.signInWithOAuth.mockResolvedValueOnce({
      data: { provider: "google", url: null },
      error: { message: "Provider disabled" },
    });
    renderWithProviders("/login", <LoginPage />);

    await user.click(screen.getByRole("button", { name: /continue with google/i }));

    expect(
      await screen.findByText(/unable to start google sign-in right now/i)
    ).toBeInTheDocument();
  });

  it("initiates GitHub OAuth via Continue with GitHub and prevents duplicate clicks", async () => {
    const user = userEvent.setup();
    mockAuth.signInWithOAuth.mockResolvedValueOnce({
      data: { provider: "github", url: "https://github.com/login/oauth/authorize" },
      error: null,
    });
    renderWithProviders("/login", <LoginPage />);

    const githubBtn = screen.getByRole("button", { name: /continue with github/i });
    await user.click(githubBtn);

    expect(mockAuth.signInWithOAuth).toHaveBeenCalledWith({
      provider: "github",
      options: {
        redirectTo: "http://localhost:5173/auth/callback",
        scopes: "read:user user:email",
      },
    });
    expect(screen.getByRole("button", { name: /redirecting to github/i })).toBeDisabled();
  });

  it("displays accessible error message when GitHub OAuth fails to start", async () => {
    const user = userEvent.setup();
    mockAuth.signInWithOAuth.mockResolvedValueOnce({
      data: { provider: "github", url: null },
      error: { message: "Provider disabled" },
    });
    renderWithProviders("/login", <LoginPage />);

    await user.click(screen.getByRole("button", { name: /continue with github/i }));

    expect(
      await screen.findByText(/unable to start github sign-in right now/i)
    ).toBeInTheDocument();
  });
});
