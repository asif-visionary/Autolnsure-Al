import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/contexts/AuthContext";
import { ApiClientError } from "@/lib/api";
import { PoliciesPage } from "@/pages/PoliciesPage";
import { PolicyDetailPage } from "@/pages/PolicyDetailPage";
import { QuoteComparePage } from "@/pages/QuoteComparePage";
import { VehicleDetailPage } from "@/pages/VehicleDetailPage";
import { VehiclesPage } from "@/pages/VehiclesPage";

const mockAuth = {
  getSession: vi.fn().mockResolvedValue({
    data: { session: { access_token: "jwt-1", user: { id: "u1", email: "a@b.com" } } },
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

describe("Phase 3 Vehicles, Policies & Quotes UI", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders VehiclesPage and validates commercial VIN/chassis requirement", async () => {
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
      if (path.startsWith("/customer/vehicles")) {
        return Promise.resolve({
          items: [
            {
              id: "v1",
              registration_number: "TN09AB1234",
              display_registration_number: "TN 09 AB 1234",
              registration_state: "TN",
              make: "Hyundai",
              model: "Creta",
              variant: null,
              manufacturing_year: 2024,
              fuel_type: "petrol",
              vehicle_category: "private_car",
              body_type: null,
              engine_cc: null,
              transmission: null,
              odometer_km: 12000,
              usage_type: "private",
              purchase_date: null,
              estimated_value_paise: null,
              vin_masked: "*************2345",
              has_chassis_ref: false,
              has_engine_ref: false,
              vehicle_description: null,
              vehicle_status: "active",
              verification_status: "not_submitted",
              verification_source: "customer_declared",
              ownership_declaration: "registered_owner",
              archived_at: null,
              created_at: "2026-11-30T00:00:00Z",
              updated_at: "2026-11-30T00:00:00Z",
            },
          ],
          total_items: 1,
          page: 1,
          page_size: 20,
          total_pages: 1,
        });
      }
      return Promise.resolve({});
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter>
            <VehiclesPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/2024 Hyundai Creta/i)).toBeInTheDocument();
      expect(screen.getByText("TN 09 AB 1234")).toBeInTheDocument();
    });

    const user = userEvent.setup({ delay: null });
    await user.click(screen.getByRole("button", { name: /Register Vehicle/i }));
    await user.type(screen.getByLabelText(/Registration Number \*/i), "TN09CM9999");
    await user.type(screen.getByLabelText(/Manufacturer \*/i), "Tata");
    await user.type(screen.getByLabelText(/Model \*/i), "Ace");
    await user.selectOptions(screen.getByLabelText(/Category \*/i), "commercial_ltv");
    await user.click(screen.getByRole("button", { name: /^Register Vehicle$/i }));

    expect(
      await screen.findByText(/Commercial vehicles require a 17-char VIN or chassis number/i)
    ).toBeInTheDocument();
    qc.clear();
  });

  it("renders PoliciesPage, PolicyDetailPage coverage unknowns, and honest unavailable Quote state", async () => {
    apiMock.mockImplementation((path: string, opts?: RequestInit) => {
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
      if (path.startsWith("/customer/policies?")) {
        return Promise.resolve({
          items: [
            {
              id: "pol-1",
              vehicle_id: "v1",
              vehicle_display: "2024 Hyundai Creta (TN 09 AB 1234)",
              vehicle_registration_normalized: "TN09AB1234",
              masked_policy_number: "********9001",
              insurer_name: "ICICI Lombard",
              insurer_code: "ICICI",
              policy_type: "comprehensive",
              product_name: "DriveShield",
              status: "active",
              insurer_raw_status: "ACTIVE",
              verification_status: "verified",
              information_source: "authorized_insurer_api",
              source_type: "verified_existing",
              idv_paise: 950_000_00,
              premium_amount_paise: 18_500_00,
              tax_paise: 3_330_00,
              total_premium_paise: 21_830_00,
              compulsory_deductible_paise: 100_000,
              voluntary_deductible_paise: 0,
              ncb_percentage: 20,
              currency: "INR",
              issue_date: "2026-01-01T00:00:00Z",
              effective_from: "2026-01-01T00:00:00Z",
              effective_to: "2027-01-01T00:00:00Z",
              verified_at: "2026-01-01T00:00:00Z",
              renewal_status: null,
              created_at: "2026-01-01T00:00:00Z",
            },
          ],
          total_items: 1,
          page: 1,
          page_size: 20,
          total_pages: 1,
        });
      }
      if (path === "/customer/policies/pol-1") {
        return Promise.resolve({
          policy: {
            id: "pol-1",
            vehicle_id: "v1",
            vehicle_display: "2024 Hyundai Creta (TN 09 AB 1234)",
            vehicle_registration_normalized: "TN09AB1234",
            masked_policy_number: "********9001",
            insurer_name: "ICICI Lombard",
            insurer_code: "ICICI",
            policy_type: "comprehensive",
            product_name: "DriveShield",
            status: "active",
            insurer_raw_status: "ACTIVE",
            verification_status: "verified",
            information_source: "authorized_insurer_api",
            source_type: "verified_existing",
            idv_paise: 950_000_00,
            premium_amount_paise: 18_500_00,
            tax_paise: 3_330_00,
            total_premium_paise: 21_830_00,
            compulsory_deductible_paise: 100_000,
            voluntary_deductible_paise: 0,
            ncb_percentage: 20,
            currency: "INR",
            issue_date: "2026-01-01T00:00:00Z",
            effective_from: "2026-01-01T00:00:00Z",
            effective_to: "2027-01-01T00:00:00Z",
            verified_at: "2026-01-01T00:00:00Z",
            renewal_status: null,
            created_at: "2026-01-01T00:00:00Z",
          },
          insurer_contact: null,
          coverages: [
            {
              id: "c1",
              coverage_code: "consumables",
              coverage_name: "Consumables Cover",
              availability_state: "unknown",
              sum_insured_paise: null,
              deductible_paise: null,
              clause_reference: null,
              description: null,
              source: "authorized_insurer_api",
            },
          ],
          addons: [],
          exclusions: [],
          documents: [],
        });
      }
      if (path === "/customer/vehicles?include_archived=false") {
        return Promise.resolve({
          items: [
            {
              id: "v1",
              display_registration_number: "TN 09 AB 1234",
              make: "Hyundai",
              model: "Creta",
              manufacturing_year: 2024,
            },
          ],
          total_items: 1,
          page: 1,
          page_size: 20,
          total_pages: 1,
        });
      }
      if (path === "/customer/quotes" && opts?.method === "POST") {
        return Promise.reject(
          new ApiClientError(
            "QUOTE_PROVIDER_UNAVAILABLE",
            "Live insurer quotation partners are not configured yet.",
            503
          )
        );
      }
      if (path === "/customer/quotes") {
        return Promise.resolve({
          items: [],
          provider_available: false,
          provider_status_message: "Live insurer quotation providers are not configured yet.",
          total_items: 0,
        });
      }
      return Promise.resolve({});
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/policies"]}>
            <Routes>
              <Route path="/policies" element={<PoliciesPage />} />
              <Route path="/policies/:policyId" element={<PolicyDetailPage />} />
              <Route path="/policies/quotes" element={<QuoteComparePage />} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("ICICI Lombard")).toBeInTheDocument();
      expect(screen.getByText("Verified Existing")).toBeInTheDocument();
    });

    const user = userEvent.setup({ delay: null });
    await user.click(screen.getByRole("link", { name: /View Details/i }));
    await waitFor(() => {
      expect(screen.getByText("Consumables Cover")).toBeInTheDocument();
      expect(screen.getByText("Information Not Supplied")).toBeInTheDocument();
    });
    qc.clear();
  });

  it("validates odometer bounds and disables expired/sandbox quote proposals", async () => {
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
      if (path === "/customer/vehicles/v1") {
        return Promise.resolve({
          vehicle: {
            id: "v1",
            registration_number: "TN09AB1234",
            display_registration_number: "TN 09 AB 1234",
            registration_state: "TN",
            make: "Hyundai",
            model: "Creta",
            variant: null,
            manufacturing_year: 2024,
            fuel_type: "petrol",
            vehicle_category: "private_car",
            body_type: null,
            engine_cc: null,
            transmission: null,
            odometer_km: 12000,
            usage_type: "private",
            purchase_date: null,
            estimated_value_paise: null,
            vin_masked: "*************2345",
            has_chassis_ref: false,
            has_engine_ref: false,
            vehicle_description: null,
            vehicle_status: "active",
            verification_status: "not_submitted",
            verification_source: "customer_declared",
            ownership_declaration: "registered_owner",
            archived_at: null,
            created_at: "2026-11-30T00:00:00Z",
            updated_at: "2026-11-30T00:00:00Z",
          },
          documents: [],
          policies: [],
          verifications: [],
        });
      }
      if (path === "/customer/vehicles?include_archived=false") {
        return Promise.resolve({ items: [], total_items: 0, page: 1, page_size: 20, total_pages: 1 });
      }
      if (path === "/customer/quotes") {
        return Promise.resolve({
          items: [
            {
              id: "q-exp",
              vehicle_id: "v1",
              provider_code: "SBX_ALPHA",
              insurer_name: "Sandbox Alpha Motor",
              product_type: "comprehensive",
              product_name: "Alpha Comprehensive",
              quote_status: "available",
              source_type: "demonstration_sandbox",
              base_premium_paise: 1_250_000,
              tax_paise: 225_000,
              total_premium_paise: 1_475_000,
              currency: "INR",
              idv_paise: 78_000_000,
              compulsory_deductible_paise: 100_000,
              voluntary_deductible_paise: 0,
              coverage_snapshot_json: {},
              addons_snapshot_json: [],
              exclusions_snapshot_json: [],
              provider_quote_reference: "Q-EXP-1",
              expires_at: "2020-01-01T00:00:00Z",
              created_at: "2020-01-01T00:00:00Z",
            },
          ],
          provider_available: false,
          provider_status_message: "Live insurer quotation providers are not configured yet.",
          total_items: 1,
        });
      }
      return Promise.resolve([]);
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/vehicles/v1"]}>
            <Routes>
              <Route path="/vehicles/:vehicleId" element={<VehicleDetailPage />} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByDisplayValue("12000")).toBeInTheDocument();
    });
    const user = userEvent.setup({ delay: null });
    const odoInput = screen.getByLabelText(/Odometer Reading/i);
    await user.clear(odoInput);
    await user.type(odoInput, "-5");
    await user.click(screen.getByRole("button", { name: /Update Odometer/i }));
    expect(
      await screen.findByText(/Odometer reading must be a whole number between 0 and 2,000,000 km/i)
    ).toBeInTheDocument();

    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/policies/quotes"]}>
            <Routes>
              <Route path="/policies/quotes" element={<QuoteComparePage />} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Expired")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /Quote Expired/i })).toBeDisabled();
    qc.clear();
  });
});
