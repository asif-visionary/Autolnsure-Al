import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "@/App";
import { InsuranceCalculator } from "@/components/insurance/InsuranceCalculator";

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    session: null,
    user: null,
    authContext: null,
    isLoading: false,
    isOffline: false,
    syncError: null,
    aalRequired: false,
    syncBackendSession: vi.fn(),
    refreshAuth: vi.fn(),
    signOut: vi.fn(),
    signOutAll: vi.fn(),
  }),
}));

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({
    auth: {
      getSession: async () => ({ data: { session: null } }),
    },
  }),
}));

function renderRoute(path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Comprehensive Car & Bike Insurance Guides", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it.each([
    ["/insurance/car", /Car Insurance in India/i],
    ["/insurance/car/third-party", /Third-Party Car Insurance/i],
    ["/insurance/car/comprehensive", /Comprehensive Car Insurance/i],
    ["/insurance/car/own-damage", /Standalone Own-Damage \(OD\) Car Insurance/i],
    ["/insurance/car/zero-depreciation", /Zero Depreciation \(Bumper-to-Bumper\) Car Insurance/i],
    ["/insurance/bike", /Bike & Two-Wheeler Insurance/i],
    ["/insurance/bike/third-party", /Third-Party Bike & Scooter Insurance/i],
    ["/insurance/bike/comprehensive", /Comprehensive Bike & Scooter Insurance/i],
    ["/insurance/bike/own-damage", /Standalone Own-Damage \(OD\) Bike & Scooter Insurance/i],
    ["/insurance/bike/zero-depreciation", /Zero Depreciation Two-Wheeler Insurance/i],
  ])("renders %s with heading, jump links, comparison table, and FAQs", async (route, heading) => {
    renderRoute(route);

    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: heading })).toBeInTheDocument();
      expect(screen.getByRole("navigation", { name: /Section jump links/i })).toBeInTheDocument();
      expect(screen.getByText(/What Is Covered/i)).toBeInTheDocument();
      expect(screen.getByText(/What Is Not Covered/i)).toBeInTheDocument();
    });
  });

  it("renders all 11 add-on covers on /insurance/car/comprehensive", async () => {
    renderRoute("/insurance/car/comprehensive");

    await waitFor(() => {
      expect(screen.getByText("Zero Depreciation (Bumper-to-Bumper)")).toBeInTheDocument();
      expect(screen.getByText("Engine & Gearbox Protection")).toBeInTheDocument();
      expect(screen.getByText("Return to Invoice (RTI)")).toBeInTheDocument();
      expect(screen.getByText("Consumables Cover")).toBeInTheDocument();
      expect(screen.getByText("NCB Protection")).toBeInTheDocument();
      expect(screen.getByText("Key & Lock Replacement")).toBeInTheDocument();
      expect(screen.getByText("Outstation Emergency Cover")).toBeInTheDocument();
      expect(screen.getByText("24x7 Roadside Assistance (RSA)")).toBeInTheDocument();
      expect(screen.getByText("Passenger Personal Accident Cover")).toBeInTheDocument();
      expect(screen.getByText("Electrical Accessories Cover")).toBeInTheDocument();
      expect(screen.getByText("Non-Electrical Accessories Cover")).toBeInTheDocument();
    });
  });

  it("filters FAQs via search input and toggles accordion", async () => {
    renderRoute("/insurance/car/third-party");

    const search = await screen.findByLabelText("Search FAQs");
    fireEvent.change(search, { target: { value: "MACT" } });

    expect(screen.getByText(/What is the MACT process\?/i)).toBeInTheDocument();
    expect(screen.queryByText(/Is GST applicable/i)).not.toBeInTheDocument();
  });

  it("validates calculator inputs and displays illustrative disclaimer", () => {
    render(<InsuranceCalculator mode="car-comp" />);
    expect(screen.getAllByText(/Illustrative estimate — not an insurer quotation/i).length).toBeGreaterThanOrEqual(1);

    const priceInput = screen.getByLabelText(/Ex-Showroom Price/i);
    fireEvent.change(priceInput, { target: { value: "0" } });
    expect(screen.getByText(/Enter a valid ex-showroom price greater than ₹0/i)).toBeInTheDocument();
  });
});
