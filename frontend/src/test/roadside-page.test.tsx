import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { fetchCustomerPolicies } from "@/lib/insurance-api";
import { RoadsidePage } from "@/pages/RoadsidePage";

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

const SAMPLE_POLICY = {
  id: "pol-cust-a-1",
  vehicle_id: "veh-cust-a-1",
  vehicle_display: "Hyundai Creta (KA01AB1234)",
  vehicle_registration_normalized: "KA01AB1234",
  masked_policy_number: "******7890",
  insurer_name: "HDFC ERGO",
  insurer_code: "HDFC_ERGO",
  policy_type: "comprehensive",
  product_name: "Motor Secure",
  status: "active",
  insurer_raw_status: "ACTIVE",
  verification_status: "verified",
  information_source: "insurer_api",
  source_type: "insurer_verified",
  idv_paise: 85000000,
  premium_amount_paise: 1500000,
  tax_paise: 270000,
  total_premium_paise: 1770000,
  compulsory_deductible_paise: 100000,
  voluntary_deductible_paise: 0,
  ncb_percentage: 20,
  currency: "INR",
  issue_date: null,
  effective_from: "2026-01-01T00:00:00Z",
  effective_to: "2027-01-01T00:00:00Z",
  verified_at: null,
  renewal_status: null,
  created_at: "2026-01-01T00:00:00Z",
};

const SAMPLE_VEHICLE = {
  id: "veh-cust-a-1",
  registration_number: "KA01AB1234",
  display_registration_number: "KA01AB1234",
  registration_state: "KA",
  make: "Hyundai",
  model: "Creta",
  variant: "SX",
  manufacturing_year: 2023,
  fuel_type: "petrol",
  vehicle_category: "private_car",
  body_type: "SUV",
  engine_cc: 1497,
  transmission: "Manual",
  odometer_km: 12000,
  usage_type: "private",
  purchase_date: null,
  estimated_value_paise: 85000000,
  vin_masked: "****1234",
  has_chassis_ref: true,
  has_engine_ref: true,
  vehicle_description: null,
  vehicle_status: "active",
  verification_status: "verified",
  verification_source: null,
  ownership_declaration: "self",
  archived_at: null,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function setAuthenticatedUser(userId = "cust-a") {
  mockUseAuth.mockReturnValue({
    session: { access_token: `token-${userId}`, user: { id: userId } },
    user: { id: userId, email: `${userId}@example.com` },
    authContext: {
      user_id: userId,
      email: `${userId}@example.com`,
      email_verified: true,
      phone_e164: "+919876543210",
      phone_verified: true,
      role: "customer",
      onboarding_status: "completed",
      onboarding_step: 4,
      mfa_enrolled: false,
      aal: "aal1",
      account_status: "active",
    },
    isLoading: false,
    isOffline: false,
    aalRequired: false,
    signOut: vi.fn(),
    refreshAuthContext: vi.fn(),
  });
}

function renderRoadside() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <RoadsidePage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function mockRoadsideFetch(policiesResponse: () => Response) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes("/customer/policies")) {
      return policiesResponse();
    }
    if (url.includes("/customer/vehicles")) {
      return new Response(
        JSON.stringify({
          items: [SAMPLE_VEHICLE],
          total_items: 1,
          page: 1,
          page_size: 20,
          total_pages: 1,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (url.includes("/customer/roadside-assistance/services")) {
      return new Response(
        JSON.stringify({ services: [], notice: "Mock notice" }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (url.includes("/customer/emergency-contacts")) {
      return new Response(
        JSON.stringify({ disclaimer: "Emergency", contacts: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (url.includes("/customer/roadside-assistance/requests")) {
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify({}), { status: 200 });
  });
}

describe("fetchCustomerPolicies & RoadsidePage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    setAuthenticatedUser("cust-a");
  });

  it("1. extracts policies when API returns a direct array", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify([SAMPLE_POLICY]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      )
    );
    const result = await fetchCustomerPolicies();
    expect(result).toHaveLength(1);
    expect(result[0]?.id).toBe("pol-cust-a-1");
  });

  it("2. extracts policies from PolicyListResponse envelope and renders RoadsidePage without crashing", async () => {
    vi.stubGlobal(
      "fetch",
      mockRoadsideFetch(() =>
        new Response(
          JSON.stringify({
            items: [SAMPLE_POLICY],
            total_items: 1,
            page: 1,
            page_size: 20,
            total_pages: 1,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
    );

    renderRoadside();

    await waitFor(() => {
      expect(screen.getByText(/HDFC ERGO \(\*\*\*\*\*\*7890\)/)).toBeInTheDocument();
      expect(screen.getByText(/Hyundai Creta \(KA01AB1234\)/)).toBeInTheDocument();
    });
  });

  it("3. handles an empty array from policies API", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      )
    );
    const result = await fetchCustomerPolicies();
    expect(result).toEqual([]);
  });

  it("4. shows empty state on RoadsidePage when customer has no policies", async () => {
    vi.stubGlobal(
      "fetch",
      mockRoadsideFetch(() =>
        new Response(
          JSON.stringify({
            items: [],
            total_items: 0,
            page: 1,
            page_size: 20,
            total_pages: 0,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      )
    );

    renderRoadside();

    await waitFor(() => {
      expect(screen.getByText("No policies linked yet")).toBeInTheDocument();
    });
  });

  it("5. rejects null or missing data from policies API instead of silently coercing", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response("null", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      )
    );
    await expect(fetchCustomerPolicies()).rejects.toThrow(/Unexpected empty response/i);
  });

  it("6. displays error state when API returns an unexpected object format", async () => {
    vi.stubGlobal(
      "fetch",
      mockRoadsideFetch(() =>
        new Response(JSON.stringify({ unexpected: true }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      )
    );

    renderRoadside();

    await waitFor(() => {
      expect(screen.getByText("Could not load your policies")).toBeInTheDocument();
      expect(screen.getByText(/expected items array/i)).toBeInTheDocument();
    });
  });

  it("7. displays error state when policies API fails with a network error", async () => {
    vi.stubGlobal(
      "fetch",
      mockRoadsideFetch(() => {
        throw new TypeError("Failed to fetch");
      })
    );

    renderRoadside();

    await waitFor(() => {
      expect(screen.getByText("Could not load your policies")).toBeInTheDocument();
    });
  });

  it("8. does not fetch customer policies or vehicles when user is unauthenticated", async () => {
    mockUseAuth.mockReturnValue({
      session: null,
      user: null,
      authContext: null,
      isLoading: false,
      isOffline: false,
      aalRequired: false,
      signOut: vi.fn(),
      refreshAuthContext: vi.fn(),
    });
    const fetchSpy = vi.fn(
      async (_input: RequestInfo | URL, _init?: RequestInit) =>
        new Response(JSON.stringify({}), { status: 200 })
    );
    vi.stubGlobal("fetch", fetchSpy);

    renderRoadside();

    await waitFor(() => {
      expect(screen.getByText("No roadside requests yet")).toBeInTheDocument();
    });
    const calledUrls = fetchSpy.mock.calls.map((c) => String(c[0]));
    expect(calledUrls.some((u) => u.includes("/customer/policies"))).toBe(false);
    expect(calledUrls.some((u) => u.includes("/customer/vehicles"))).toBe(false);
  });

  it("9. scopes policies query by authenticated customer ID and sends customer bearer token", async () => {
    const fetchSpy = vi.fn(
      async (input: RequestInfo | URL, _init?: RequestInit) =>
        mockRoadsideFetch(() =>
          new Response(
            JSON.stringify({
              items: [SAMPLE_POLICY],
              total_items: 1,
              page: 1,
              page_size: 20,
              total_pages: 1,
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        )(input)
    );
    vi.stubGlobal("fetch", fetchSpy);

    renderRoadside();

    await waitFor(() => {
      expect(screen.getByText(/HDFC ERGO \(\*\*\*\*\*\*7890\)/)).toBeInTheDocument();
    });

    const policyCall = fetchSpy.mock.calls.find((c) =>
      String(c[0]).includes("/customer/policies")
    );
    expect(policyCall).toBeDefined();
    const init = policyCall?.[1] as RequestInit | undefined;
    const headers = new Headers(init?.headers);
    expect(headers.get("Authorization")).toBe("Bearer token-cust-a");
  });
});
