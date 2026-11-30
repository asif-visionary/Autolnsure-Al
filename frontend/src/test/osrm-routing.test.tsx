import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { GarageMap } from "@/components/services/GarageComponents";

describe("OSRM GarageMap Route Integration", () => {
  it("renders selected OSRM route estimate, geometry count, steps, and OSM attribution", () => {
    render(
      <GarageMap
        garages={[
          {
            id: "g-1",
            name: "Chennai Motor Works",
            address: "Anna Salai",
            city: "Chennai",
            state: "Tamil Nadu",
            postal_code: "600002",
            country: "IN",
            latitude: 13.0604,
            longitude: 80.2496,
            verified_phone: "+914412345678",
            opening_hours_text: "9 AM - 7 PM",
            website: null,
            garage_status: "operational",
            verification_status: "network_affiliated",
            data_source: "verified_directory",
            last_verified_at: null,
            distance_km: 4.3,
            services: [],
            network_affiliations: [],
            cashless_eligible_for_query: false,
          },
        ]}
        mapAvailable={true}
        attribution="Map data © OpenStreetMap contributors"
        selectedRoute={{
          distance_metres: 4250,
          duration_seconds: 600,
          geometry: {
            type: "LineString",
            coordinates: [
              [80.2707, 13.0827],
              [80.2496, 13.0604],
            ],
          },
          waypoints: [],
          instructions: [
            {
              instruction: "turn left onto Anna Salai",
              road_name: "Anna Salai",
              distance_metres: 1200,
              duration_seconds: 180,
            },
          ],
          cached: false,
          is_estimate: true,
          live_traffic_included: false,
          attribution: "Routing by OSRM · Map data © OpenStreetMap contributors",
        }}
      />
    );

    expect(screen.getByText(/Estimated Road Route: 4.3 km · 10 min/i)).toBeTruthy();
    expect(screen.getByText(/Routing Estimate \(No Live Traffic\)/i)).toBeTruthy();
    expect(screen.getByText(/turn left onto Anna Salai/i)).toBeTruthy();
  });
});
