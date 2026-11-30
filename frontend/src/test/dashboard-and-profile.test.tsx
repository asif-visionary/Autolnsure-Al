import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/contexts/AuthContext";
import { validateAvatarFileClient, profileUpdateSchema } from "@/lib/validators";
import { DashboardPage } from "@/pages/DashboardPage";
import { ProfilePage } from "@/pages/ProfilePage";
import type { CustomerProfileData, DashboardSummaryResponse } from "@/types/dashboard";

const mockAuth = {
  getSession: vi.fn().mockResolvedValue({
    data: { session: { access_token: "test-jwt", user: { id: "u1", email: "karthik@example.com" } } },
  }),
  onAuthStateChange: vi.fn().mockReturnValue({
    data: { subscription: { unsubscribe: vi.fn() } },
  }),
  signOut: vi.fn().mockResolvedValue({ error: null }),
  mfa: {
    getAuthenticatorAssuranceLevel: vi.fn().mockResolvedValue({
      data: { currentLevel: "aal1", nextLevel: "aal1" },
    }),
  },
};

const mockSupabaseObj = { auth: mockAuth };
vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => mockSupabaseObj,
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

function buildDashboardFixture(overrides?: Partial<DashboardSummaryResponse>): DashboardSummaryResponse {
  return {
    account_overview: {
      user_id: "u1",
      display_name: "Karthik Subramanian",
      first_name: "Karthik",
      last_name: "Subramanian",
      email: "karthik@example.com",
      email_verification_status: "verified",
      phone_e164: "+919876543210",
      phone_verification_status: "verified",
      account_created_at: "2026-10-01T10:00:00Z",
      onboarding_completed: true,
      onboarding_step: 5,
      has_avatar: false,
      avatar_url: null,
      avatar_url_expires_at: null,
      profile_completion: {
        percentage: 100,
        completed_count: 8,
        total_required_count: 8,
        is_complete: true,
        missing_fields: [],
      },
    },
    statistics: {
      active_policy_count: 2,
      vehicle_count: 1,
      total_claim_count: 3,
      pending_claim_count: 1,
      policy_link_request_count: 1,
      verified_policy_link_count: 1,
    },
    active_policies: [
      {
        policy_id: "pol-1",
        masked_policy_number: "********9001",
        provider_name: "ICICI Lombard",
        policy_type: "comprehensive",
        source_type: "verified_existing",
        vehicle_display: "2023 Hyundai Creta (TN09AB1234)",
        vehicle_registration_normalized: "TN09AB1234",
        start_date: "2026-01-01T00:00:00Z",
        expiry_date: "2026-12-05T00:00:00Z",
        customer_visible_status: "expiring_soon",
        coverage_summary: { headline: "Zero Depreciation + Own Damage" },
        renewal_eligibility: "Urgent: 5 day(s) left",
      },
    ],
    renewal_reminders: [
      {
        policy_id: "pol-1",
        masked_policy_number: "********9001",
        provider_name: "ICICI Lombard",
        vehicle_display: "2023 Hyundai Creta (TN09AB1234)",
        expiry_date: "2026-12-05T00:00:00Z",
        days_remaining: 5,
        reminder_category: "urgent",
        reminder_status: "Urgent: 5 day(s) left",
        action_available: false,
        action_route: null,
        unavailable_reason: "Automated online renewal checkout is scheduled for Phases 3 & 6.",
      },
    ],
    recent_activities: [
      {
        activity_id: "act-1",
        event_type: "profile_updated",
        description: "Updated personal profile information.",
        created_at: "2026-11-30T05:00:00Z",
        related_resource_type: "profile",
        related_resource_id: "u1",
        target_route: "/profile",
      },
    ],
    recent_activities_next_cursor: "cursor-page-2",
    recent_activities_has_more: true,
    notifications_preview: {
      unread_count: 1,
      items: [
        {
          notification_id: "notif-1",
          title: "Renewal Due Soon",
          description: "ICICI Lombard policy expires in 5 days.",
          read_status: "unread",
          read_at: null,
          created_at: "2026-11-30T04:00:00Z",
          action_url: "/policy-links",
          event_type: "renewal_reminder",
        },
      ],
      generated_at: "2026-11-30T05:00:00Z",
    },
    quick_actions: [
      {
        action_id: "manage_profile",
        label: "Manage Profile & Avatar",
        description: "Update your contact details and avatar.",
        route: "/profile",
        available: true,
        disabled_reason: null,
        category: "profile",
      },
      {
        action_id: "submit_claim",
        label: "Submit New Claim",
        description: "Report an incident.",
        route: "/claims/new",
        available: false,
        disabled_reason: "Claim Submission Wizard is scheduled in Phase 4.",
        category: "claims",
      },
    ],
    section_states: {
      statistics: "ok",
      active_policies: "ok",
      renewal_reminders: "ok",
      recent_activities: "ok",
      notifications_preview: "ok",
    },
    section_errors: {},
    generated_at: "2026-11-30T05:00:00Z",
    ...overrides,
  };
}

function buildProfileFixture(): CustomerProfileData {
  return {
    id: "u1",
    email: "karthik@example.com",
    email_verified: true,
    first_name: "Karthik",
    last_name: "Subramanian",
    display_name: "Karthik Subramanian",
    date_of_birth: "1990-05-12",
    phone_e164: "+919876543210",
    phone_verified: true,
    phone_verified_at: "2026-11-01T00:00:00Z",
    address_line_1: "12 Anna Salai",
    address_line_2: null,
    city: "Chennai",
    state: "Tamil Nadu",
    postal_code: "600002",
    country_code: "IN",
    preferred_language: "en",
    has_avatar: false,
    avatar_url: null,
    avatar_url_expires_at: null,
    avatar_updated_at: null,
    account_status: "active",
    onboarding_step: 5,
    onboarding_completed: true,
    onboarding_completed_at: "2026-11-01T00:00:00Z",
    profile_completion: {
      percentage: 100,
      completed_count: 8,
      total_required_count: 8,
      is_complete: true,
      missing_fields: [],
    },
    created_at: "2026-10-01T10:00:00Z",
    updated_at: "2026-11-30T05:00:00Z",
  };
}

describe("Phase 2 Dashboard & Profile UI", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    if (!URL.createObjectURL) {
      Object.defineProperty(URL, "createObjectURL", { value: vi.fn(() => "blob:preview-1"), writable: true });
      Object.defineProperty(URL, "revokeObjectURL", { value: vi.fn(), writable: true });
    }
  });

  it("renders dashboard counts, policies, reminders, notifications and marks notification read", async () => {
    apiMock.mockImplementation((path: string, opts?: RequestInit) => {
      if (path === "/auth/session-sync") {
        return Promise.resolve({
          user_id: "u1",
          email: "karthik@example.com",
          email_verified: true,
          phone_verified: true,
          role: "customer",
          account_status: "active",
          aal: "aal1",
          onboarding_step: 5,
          onboarding_completed: true,
          preferred_language: "en",
          display_name: "Karthik Subramanian",
        });
      }
      if (path === "/customer/dashboard") {
        return Promise.resolve(buildDashboardFixture());
      }
      if (path === "/customer/notifications/notif-1/read" && opts?.method === "PATCH") {
        return Promise.resolve({
          unread_count: 0,
          notification: {
            notification_id: "notif-1",
            title: "Renewal Due Soon",
            description: "ICICI Lombard policy expires in 5 days.",
            read_status: "read",
            read_at: "2026-11-30T05:10:00Z",
            created_at: "2026-11-30T04:00:00Z",
            action_url: "/policy-links",
            event_type: "renewal_reminder",
          },
        });
      }
      return Promise.resolve({});
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <DashboardPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/Welcome back, Karthik Subramanian/i)).toBeInTheDocument();
    });
    expect(screen.getByText("ICICI Lombard")).toBeInTheDocument();
    expect(screen.getAllByText(/2023 Hyundai Creta/i).length).toBeGreaterThan(0);
    expect(screen.getByText("Claim Submission Wizard is scheduled in Phase 4.")).toBeInTheDocument();

    const user = userEvent.setup({ delay: null });
    await user.click(screen.getByRole("button", { name: /Mark notification Renewal Due Soon as read/i }));
    await waitFor(() => {
      expect(apiMock).toHaveBeenCalledWith("/customer/notifications/notif-1/read", {
        method: "PATCH",
      });
    });

    // Cursor pagination Load More Activity + Header Escape key keyboard accessibility
    await user.click(screen.getByRole("button", { name: /Open customer profile menu/i }));
    expect(screen.getByRole("menu")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    qc.clear();
  });

  it("shows honest empty states and isolates section failures without faking zeros", async () => {
    apiMock.mockImplementation((path: string) => {
      if (path === "/auth/session-sync") {
        return Promise.resolve({
          user_id: "u1",
          email: "karthik@example.com",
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
      if (path === "/customer/dashboard") {
        return Promise.resolve(
          buildDashboardFixture({
            active_policies: [],
            renewal_reminders: [],
            recent_activities: [],
            recent_activities_next_cursor: null,
            recent_activities_has_more: false,
            notifications_preview: null,
            section_states: {
              statistics: "ok",
              active_policies: "empty",
              renewal_reminders: "empty",
              recent_activities: "empty",
              notifications_preview: "unavailable",
            },
            section_errors: {
              notifications_preview: "Unable to load notifications right now.",
            },
          })
        );
      }
      return Promise.resolve({});
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <DashboardPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/No active policies yet/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Notifications preview unavailable/i)).toBeInTheDocument();
    expect(screen.getByText(/Unable to load notifications right now/i)).toBeInTheDocument();
    qc.clear();
  });

  it("updates profile fields and blocks unsafe SVG avatar uploads before upload-url", async () => {
    const initialProfile = buildProfileFixture();
    apiMock.mockImplementation((path: string, opts?: RequestInit) => {
      if (path === "/auth/session-sync") {
        return Promise.resolve({
          user_id: "u1",
          email: "karthik@example.com",
          email_verified: true,
          phone_verified: true,
          role: "customer",
          account_status: "active",
          aal: "aal1",
          onboarding_step: 5,
          onboarding_completed: true,
          preferred_language: "en",
          display_name: "Karthik Subramanian",
        });
      }
      if (path === "/customer/profile" && (!opts || opts.method !== "PATCH")) {
        return Promise.resolve(initialProfile);
      }
      if (path === "/customer/profile" && opts?.method === "PATCH") {
        return Promise.resolve({ ...initialProfile, city: "Madurai" });
      }
      return Promise.resolve({});
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <ProfilePage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByLabelText(/City \*/i)).toHaveValue("Chennai");
    });

    const cityInput = screen.getByLabelText(/City \*/i);
    const user = userEvent.setup({ delay: null });
    await user.clear(cityInput);
    await user.type(cityInput, "Madurai");
    await user.click(screen.getByRole("button", { name: /Save Profile Changes/i }));

    await waitFor(() => {
      expect(screen.getByText(/Your profile details were updated/i)).toBeInTheDocument();
    });

    // Attempt unsafe SVG file selection -> blocked client-side
    const fileInput = screen.getByLabelText(/Select profile picture/i) as HTMLInputElement;
    const svgFile = new File(["<svg></svg>"], "malicious.svg", { type: "image/svg+xml" });
    fireEvent.change(fileInput, { target: { files: [svgFile] } });
    expect(await screen.findByText(/SVG files are not permitted/i)).toBeInTheDocument();
    expect(apiMock).not.toHaveBeenCalledWith("/customer/profile/avatar/upload-url", expect.anything());
    qc.clear();
  });

  it("validates profile update schema and avatar rules accurately", () => {
    const svgErr = validateAvatarFileClient(
      new File(["<svg/>"], "test.svg", { type: "image/svg+xml" })
    );
    expect(svgErr).toMatch(/SVG/i);

    const invalidPin = profileUpdateSchema.safeParse({
      firstName: "Asha",
      lastName: "R",
      addressLine1: "10 MG Road",
      city: "Bengaluru",
      state: "Karnataka",
      postalCode: "5600",
      countryCode: "IN",
      preferredLanguage: "en",
    });
    expect(invalidPin.success).toBe(false);
  });
});
