import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { LifeDashboardPage } from "@/pages/LifeDashboardPage";
import { LifeInsuranceLandingPage } from "@/pages/LifeInsuranceLandingPage";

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

const MOCK_LIFE_PRODUCTS = [
  {
    id: "life-term-1",
    code: "LIFE-TERM-REF-01",
    name: "AutoInsure Reference Pure Term Plan",
    insurer_name: "Reference Schedule (Demo)",
    product_category: "term_life",
    orientation: "protection",
    min_sum_assured_paise: 250_000_000,
    max_sum_assured_paise: 5_000_000_000,
    min_entry_age: 18,
    max_entry_age: 65,
    min_policy_term_years: 10,
    max_policy_term_years: 40,
    payment_modes: ["annual", "monthly"],
    death_benefit_summary: "100% Sum Assured paid to nominees on death during term.",
    maturity_benefit_summary: "No maturity payout under pure protection term plan.",
    return_of_premium_available: false,
    flexible_cover_supported: true,
    riders: [],
    medical_underwriting_summary: "Standard tele/medical underwriting based on age & cover.",
    exclusions: ["12-month suicide clause"],
    grace_period_days: 30,
    revival_window_years: 5,
    free_look_days: 30,
    base_rate_per_lakh_paise: 9500,
    source_reference: "IRDAI Reference Schedule",
    last_verified_date: "2026-12-01",
    is_reference_only: true,
  },
];

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Life Insurance Module", () => {
  beforeEach(() => {
    mockUseAuth.mockReturnValue({
      session: { access_token: "test-token", user: { email: "cust@example.com" } },
      role: "customer",
      isAuthenticated: true,
      loading: false,
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/life/products")) {
          return new Response(JSON.stringify(MOCK_LIFE_PRODUCTS), { status: 200 });
        }
        if (url.includes("/life/calculator/premium")) {
          return new Response(
            JSON.stringify({
              product_name: "AutoInsure Reference Pure Term Plan",
              sum_assured_paise: 1_000_000_000,
              policy_term_years: 25,
              payment_frequency: "annual",
              annual_base_premium_paise: 950_000,
              rider_premium_paise: 150_000,
              gst_paise: 198_000,
              total_annual_premium_paise: 1_298_000,
              monthly_equivalent_paise: 108_167,
              total_outlay_over_term_paise: 32_450_000,
              selected_riders: ["ADB"],
              factors: ["Age 32"],
              underwriting_note: "Subject to medical underwriting.",
              is_demonstration: true,
              disclaimer: "Indicative demonstration calculation only.",
            }),
            { status: 200 },
          );
        }
        if (url.includes("/life/calculator/coverage")) {
          return new Response(
            JSON.stringify({
              pv_family_needs_inr: 9_800_000,
              total_liabilities_inr: 2_500_000,
              future_goals_inr: 1_500_000,
              existing_resources_inr: 1_500_000,
              recommended_life_cover_inr: 12_300_000,
              educational_benchmark_range_inr: [12_000_000, 18_000_000],
              assumptions_summary: "6% inflation, 8% return",
              disclaimer: "Educational cover estimation only.",
            }),
            { status: 200 },
          );
        }
        if (url.includes("/life/policies")) {
          return new Response(
            JSON.stringify([
              {
                id: "pol-life-1",
                policy_reference: "AUTO-LIFE-DEMO-001",
                insurer_name: "Reference Schedule (Demo)",
                plan_name: "AutoInsure Reference Pure Term Plan",
                life_assured_name: "Arun Kumar",
                sum_assured_paise: 1_000_000_000,
                policy_term_years: 25,
                total_premium_paise: 1_298_000,
                payment_frequency: "annual",
                policy_status: "demo_issued",
                is_demonstration: true,
                nominees: [
                  {
                    id: "nom-1",
                    policy_id: "pol-life-1",
                    full_name: "Priya Arun",
                    relationship: "Spouse",
                    date_of_birth: "1996-05-14",
                    share_percent: 100,
                    appointee_name: null,
                  },
                ],
                next_due_date: null,
              },
            ]),
            { status: 200 },
          );
        }
        if (url.includes("/life/claims")) {
          return new Response(JSON.stringify([]), { status: 200 });
        }
        return new Response(JSON.stringify({}), { status: 200 });
      }),
    );
  });

  it("renders LifeInsuranceLandingPage and runs term premium & cover calculators", async () => {
    wrap(<LifeInsuranceLandingPage />);

    expect(
      await screen.findByRole("heading", { name: /Protect Your Family's Financial Future/i }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/AutoInsure Reference Pure Term Plan/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Calculate Term Premium/i }));
    await waitFor(() => {
      expect(screen.getByText(/Estimated Annual Total:/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Calculate Recommended Cover/i }));
    await waitFor(() => {
      expect(screen.getByText(/Recommended Cover: Rs/i)).toBeInTheDocument();
    });
  });

  it("renders LifeDashboardPage with demo policy and nominee details", async () => {
    wrap(<LifeDashboardPage />);

    await waitFor(() => {
      expect(screen.getAllByText(/AUTO-LIFE-DEMO-001/i).length).toBeGreaterThan(0);
      expect(screen.getByText(/Priya Arun/i)).toBeInTheDocument();
    });
  });
});
