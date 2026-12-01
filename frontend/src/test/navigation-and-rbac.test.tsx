import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "@/App";
import { PublicHeader } from "@/components/PublicHeader";
import { CustomerHeader } from "@/components/dashboard/CustomerHeader";

const mockUseAuth = vi.fn();
const mockSignOut = vi.fn(async () => {});

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => mockUseAuth(),
}));

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({
    auth: {
      getSession: async () => ({ data: { session: mockUseAuth().session } }),
    },
  }),
}));

function setRoleSession(role: string, displayName = "Test User") {
  mockUseAuth.mockReturnValue({
    session: { access_token: `tok-${role}`, user: { id: `uid-${role}` } },
    user: { id: `uid-${role}`, email: `${role}@autoinsure.demo` },
    authContext: {
      user_id: `uid-${role}`,
      email: `${role}@autoinsure.demo`,
      email_verified: true,
      phone_e164: "+919876543210",
      phone_verified: true,
      role,
      account_status: "active",
      aal: "aal1",
      onboarding_step: 5,
      onboarding_completed: true,
      onboarding_completed_at: "2026-01-01T00:00:00Z",
      preferred_language: "en",
      display_name: displayName,
    },
    isLoading: false,
    isOffline: false,
    syncError: null,
    aalRequired: false,
    syncBackendSession: vi.fn(),
    refreshAuth: vi.fn(),
    signOut: mockSignOut,
    signOutAll: vi.fn(),
  });
}

function setLoggedOut() {
  mockUseAuth.mockReturnValue({
    session: null,
    user: null,
    authContext: null,
    isLoading: false,
    isOffline: false,
    syncError: null,
    aalRequired: false,
    syncBackendSession: vi.fn(),
    refreshAuth: vi.fn(),
    signOut: mockSignOut,
    signOutAll: vi.fn(),
  });
}

function renderRoutes(initialEntries: string[]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={initialEntries}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Public Header, Mega Menu & Role-Based Navigation", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockSignOut.mockClear();
  });

  it("shows public header with Products 4-column mega menu, Log In and Sign Up for logged-out visitors", () => {
    setLoggedOut();
    render(
      <MemoryRouter>
        <PublicHeader />
      </MemoryRouter>
    );

    expect(screen.getByText("AutoInsure AI")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Products/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^Enterprise$/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Why AutoInsure AI\?/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Support/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Log In/i })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("link", { name: /Sign Up/i })).toHaveAttribute("href", "/register");

    fireEvent.click(screen.getByRole("button", { name: /Products/i }));
    expect(screen.getByText("Car Insurance", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Bike Insurance", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("AI Products and Services", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText("Enterprise Solutions", { selector: "p" })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByText("AI Products and Services", { selector: "p" })).not.toBeInTheDocument();
  });

  it("renders Claims Officer dashboard and sidebar for claims_officer role", async () => {
    setRoleSession("claims_officer", "Priya Claims");
    renderRoutes(["/claims/dashboard"]);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Claims Officer Dashboard" })).toBeInTheDocument();
      expect(screen.getByText("Human Decision Authority")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Assigned Claims" })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Claim Decision Queue" })).toBeInTheDocument();
    });
  });

  it("renders Fraud Investigator dashboard and sidebar for fraud_investigator role", async () => {
    setRoleSession("fraud_investigator", "Arjun Fraud");
    renderRoutes(["/fraud/dashboard"]);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Fraud Investigator Dashboard" })
      ).toBeInTheDocument();
      expect(screen.getByText("Advisory Risk Indicator Notice")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Fraud Alerts" })).toBeInTheDocument();
    });
  });

  it("renders Finance Manager dashboard and sidebar for finance_manager role", async () => {
    setRoleSession("finance_manager", "Meera Finance");
    renderRoutes(["/finance/dashboard"]);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Finance Manager Dashboard" })
      ).toBeInTheDocument();
      expect(screen.getByText("Live Payment vs. Simulated Finance Boundary")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Claim Reserves" })).toBeInTheDocument();
    });
  });

  it("renders Admin dashboard and sidebar for admin role", async () => {
    setRoleSession("admin", "Admin User");
    renderRoutes(["/admin/dashboard"]);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Administrator Dashboard" })).toBeInTheDocument();
      expect(
        screen.getByRole("link", { name: "Role and Permission Management" })
      ).toBeInTheDocument();
    });
  });

  it("blocks cross-role URL navigation with 403 Access Denied", async () => {
    setRoleSession("customer", "Demo Customer");
    renderRoutes(["/admin/dashboard"]);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /403 — Access Denied/i })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Return to Your Dashboard/i })).toHaveAttribute(
        "href",
        "/customer/dashboard"
      );
    });
  });

  it("shows profile dropdown with role badge and calls signOut on Log Out", async () => {
    setRoleSession("claims_officer", "Priya Claims");
    render(
      <MemoryRouter>
        <CustomerHeader
          title="Claims Officer Dashboard"
          dark={false}
          onToggleDark={vi.fn()}
          onOpenMobileMenu={vi.fn()}
        />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: /Open customer profile menu/i }));
    expect(screen.getByText("Claims Officer")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /My Profile/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Account Settings/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Notifications/i })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Help and Support/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("menuitem", { name: /Log Out/i }));
    await waitFor(() => {
      expect(mockSignOut).toHaveBeenCalledTimes(1);
    });
  });
});
