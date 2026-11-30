import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { GaragesPage } from "@/pages/GaragesPage";

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    session: { access_token: "test-token" },
    isLoading: false,
    aalRequired: false,
    authContext: {
      user_id: "user-1",
      email: "tester@example.com",
      display_name: "Tester",
      role: "customer",
      account_status: "active",
      onboarding_completed: true,
    },
    signOut: vi.fn(),
    signOutAll: vi.fn(),
    refreshAuth: vi.fn(),
  }),
}));

vi.mock("@/lib/api", () => ({
  ApiClientError: class ApiClientError extends Error {},
  apiRequest: vi.fn(async (path: string) => {
    if (path.startsWith("/customer/garages")) {
      return {
        items: [],
        total: 0,
        directory_available: true,
        map_available: true,
        map_attribution: "Map data © OpenStreetMap contributors",
        message: null,
      };
    }
    if (path.startsWith("/location/nearby-services")) {
      return {
        items: [
          {
            osm_type: "node",
            osm_id: 12345,
            name: "Chennai Car Care (OSM)",
            category: "car_repair",
            latitude: 13.0827,
            longitude: 80.2707,
            distance_metres: 850,
            address: { street: "Anna Salai", locality: null, postcode: "600002", city: "Chennai" },
            contact: { phone: "+9144123456", website: null },
            opening_hours: "09:00-19:00",
            operator: null,
            source: "OpenStreetMap",
            verification_status: "unverified",
          },
        ],
        total_count: 1,
        osm_timestamp: "2026-11-30T10:00:00Z",
        retrieved_at: "2026-11-30T10:05:00Z",
        cached: false,
        warnings: ["OpenStreetMap facilities are community-mapped and unverified."],
        attribution: "Data © OpenStreetMap contributors (ODbL)",
      };
    }
    return {};
  }),
}));

describe("Overpass GaragesPage Integration", () => {
  it("discovers unverified OSM workshops with ODbL attribution clearly separated from verified garages", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <GaragesPage />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const btn = await screen.findByText("Discover Nearby OSM Workshops");
    fireEvent.click(btn);

    expect(await screen.findByText("Chennai Car Care (OSM)")).toBeTruthy();
    expect(screen.getByText("Unverified (OSM)")).toBeTruthy();
    expect(screen.getByText(/OpenStreetMap contributors \(ODbL\)/i)).toBeTruthy();
  });
});
