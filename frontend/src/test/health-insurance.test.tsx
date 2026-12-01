import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { HealthDashboardPage } from "@/pages/HealthDashboardPage";
import { HealthInsuranceLandingPage } from "@/pages/HealthInsuranceLandingPage";

const mockUseAuth = vi.fn();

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

const MOCK_PRODUCTS = [
  {
    id: "prod-fam-1",
    code: "HLTH-FAM-REF-01",
    name: "AutoInsure Reference Family Floater Plan",
    insurer_name: "Reference Schedule (Demo)",
    product_type: "family_floater",
    min_sum_insured_paise: 50_000_000,
    max_sum_insured_paise: 1_000_000_000,
    min_entry_age: 18,
    max_entry_age: 65,
    copayment_percent: 0,
    room_rent_limit: "Single Private AC Room",
    icu_limit: "At actuals up to Sum Insured",
    initial_waiting_days: 30,
    ped_waiting_months: 36,
    specific_disease_waiting_months: 24,
    pre_hospitalisation_days: 60,
    post_hospitalisation_days: 180,
    daycare_covered: true,
    ambulance_limit_paise: 500_000,
    ayush_covered: true,
    ncb_summary: "Shared Sum Insured with cumulative NCB",
    network_hospitals_info: "Multi-city cashless network",
    exclusions: ["Waiting-period conditions"],
    source_reference: "Reference Schedule",
    last_verified_date: "2026-12-01",
    is_reference_only: true,
  },
];

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Health Insurance Module UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockUseAuth.mockReturnValue({
      session: { access_token: "tok-cust", user: { id: "cust-1" } },
      user: { id: "cust-1", email: "cust@example.com" },
      authContext: {
        user_id: "cust-1",
        email: "cust@example.com",
        email_verified: true,
        phone_e164: "+919876543210",
        phone_verified: true,
        role: "customer",
        account_status: "active",
        aal: "aal1",
        onboarding_step: 5,
        onboarding_completed: true,
        onboarding_completed_at: "2026-01-01T00:00:00Z",
        preferred_language: "en",
        display_name: "Karthik",
      },
      isLoading: false,
      isOffline: false,
      syncError: null,
      aalRequired: false,
      syncBackendSession: vi.fn(),
      refreshAuth: vi.fn(),
      signOut: vi.fn(),
      signOutAll: vi.fn(),
    });
  });

  it("renders HealthInsuranceLandingPage with hero, comparison, estimator, tax, and AI assistant", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/health/products")) {
          return new Response(JSON.stringify(MOCK_PRODUCTS), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        if (url.includes("/health/tax/estimate")) {
          return new Response(
            JSON.stringify({
              tax_regime: "old_regime",
              eligible_80d_self_family_inr: 25000,
              eligible_80d_parents_inr: 32000,
              eligible_80d_total_inr: 57000,
              eligible_80c_inr: 150000,
              notes: [],
              disclaimer: "Informational estimate only — not professional tax advice.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        return new Response(JSON.stringify({}), { status: 200 });
      })
    );

    wrap(<HealthInsuranceLandingPage />);

    expect(
      screen.getByRole("heading", { level: 1, name: /Health Protection That Puts Your Family First/i })
    ).toBeInTheDocument();
    expect(screen.getByText(/Individual Health Insurance/i)).toBeInTheDocument();
    expect(screen.getByText(/Arogya Sanjeevani \(Reference\)/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getAllByText(/AutoInsure Reference Family Floater Plan/i).length).toBeGreaterThanOrEqual(1);
    });

    fireEvent.click(screen.getByRole("button", { name: /Estimate Tax Deduction/i }));
    await waitFor(() => {
      expect(screen.getByText(/Eligible 80D Deduction: ₹57,000/i)).toBeInTheDocument();
    });
  });

  it("renders HealthDashboardPage with policies, claims, and consent-gated application", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/health/products")) {
          return new Response(JSON.stringify(MOCK_PRODUCTS), { status: 200 });
        }
        if (url.includes("/health/policies")) {
          return new Response(
            JSON.stringify([
              {
                id: "hp-1",
                policy_reference: "HLTH-DEMO-2026-0001",
                product_type: "family_floater",
                insurer_name: "Reference Schedule (Demo)",
                plan_name: "AutoInsure Reference Family Floater Plan",
                sum_insured_paise: 100_000_000,
                total_premium_paise: 1_947_000,
                policy_status: "demo_issued",
                is_demonstration: true,
                members: [{ full_name: "Karthik", relationship: "self", age: 32 }],
                expiry_date: null,
              },
            ]),
            { status: 200 }
          );
        }
        if (url.includes("/health/claims")) {
          return new Response(JSON.stringify([]), { status: 200 });
        }
        return new Response(JSON.stringify({}), { status: 200 });
      })
    );

    wrap(<HealthDashboardPage />);

    await waitFor(() => {
      expect(screen.getByText("HLTH-DEMO-2026-0001")).toBeInTheDocument();
      expect(screen.getByText("No health claims submitted yet.")).toBeInTheDocument();
    });

    const submitBtn = screen.getByRole("button", { name: /Submit Demonstration Application/i });
    expect(submitBtn).toBeDisabled();
  });
});
