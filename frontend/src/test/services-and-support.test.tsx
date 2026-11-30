import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { GaragesPage } from "@/pages/GaragesPage";
import { RepairsPage } from "@/pages/RepairsPage";
import { RoadsidePage } from "@/pages/RoadsidePage";
import { SupportPage } from "@/pages/SupportPage";

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    session: { access_token: "test-token" },
    authContext: {
      user_id: "00000000-0000-0000-0000-000000000001",
      email: "customer@example.com",
      email_verified: true,
      role: "customer",
      onboarding_completed: true,
      phone_verified: true,
      mfa_enrolled: false,
      aal: "aal1",
      profile: { first_name: "Asha", last_name: "Devi" },
    },
    isLoading: false,
    isOffline: false,
    aalRequired: false,
    signOut: vi.fn(),
  }),
}));

const mockApiRequest = vi.fn();
vi.mock("@/lib/api", () => ({
  apiRequest: (...args: unknown[]) => mockApiRequest(...args),
}));

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Phase 7 Repairs, Garages, Roadside & Support UI", () => {
  it("renders RepairsPage with timeline, estimate, and delivery controls", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/customer/repairs") {
        return [
          {
            id: "rep-1",
            repair_reference: "REP-20261130-ABC123",
            claim_id: "clm-1",
            claim_number: "CLM-2026-0001",
            vehicle_id: "veh-1",
            vehicle_label: "Tata Nexon (KA05MN1234)",
            policy_id: "pol-1",
            garage: null,
            repair_status: "ready_for_delivery",
            delay_reason_customer: null,
            outstanding_info_note: null,
            start_date: null,
            estimated_completion_date: null,
            estimated_completion_source: null,
            completed_at: null,
            updated_at: "2026-11-30T10:00:00Z",
          },
        ];
      }
      if (path === "/customer/repairs/rep-1") {
        return {
          id: "rep-1",
          repair_reference: "REP-20261130-ABC123",
          claim_id: "clm-1",
          claim_number: "CLM-2026-0001",
          vehicle_id: "veh-1",
          vehicle_label: "Tata Nexon (KA05MN1234)",
          policy_id: "pol-1",
          garage: null,
          repair_status: "ready_for_delivery",
          delay_reason_customer: null,
          outstanding_info_note: null,
          start_date: null,
          estimated_completion_date: null,
          estimated_completion_source: null,
          completed_at: null,
          updated_at: "2026-11-30T10:00:00Z",
          timeline: [
            {
              id: "ev-1",
              repair_job_id: "rep-1",
              event_type: "vehicle_received",
              description: "Vehicle received at workshop.",
              source: "authorized_staff",
              actor_type: "staff",
              actor_reference: "ops",
              attachment_document_id: null,
              created_at: "2026-11-30T09:00:00Z",
            },
          ],
          estimates: [],
          approvals: [],
          delivery: {
            id: "del-1",
            repair_job_id: "rep-1",
            delivery_status: "ready_for_pickup",
            quality_check_status: "passed",
            pickup_location: "Indiranagar Hub",
            handover_notes: null,
            final_invoice_reference: null,
            scheduled_at: null,
            delivered_at: null,
            acknowledgement_reference: null,
            updated_at: "2026-11-30T10:00:00Z",
          },
        };
      }
      if (path === "/customer/surveyor-appointments") return [];
      if (path === "/customer/claims/clm-1/surveyor") {
        return { claim_id: "clm-1", assignment: null, appointments: [] };
      }
      return [];
    });

    renderWithProviders(<RepairsPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/REP-20261130-ABC123/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/Vehicle received at workshop/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /Confirm Vehicle Delivered/i })).toBeInTheDocument();
  });

  it("renders GaragesPage with verified cashless badge and filters", async () => {
    mockApiRequest.mockResolvedValue({
      directory_available: true,
      map_available: true,
      map_provider: "openstreetmap",
      map_tile_url_template: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
      map_attribution: "© OpenStreetMap contributors",
      geocoding_available: false,
      total: 1,
      message: null,
      items: [
        {
          id: "gar-1",
          name: "Apex Cashless Motors",
          address: "100ft Road",
          city: "Bengaluru",
          state: "Karnataka",
          postal_code: "560038",
          country: "IN",
          latitude: 12.9784,
          longitude: 77.6408,
          distance_km: 3.2,
          verified_phone: "+918040001111",
          opening_hours_text: "9 AM - 7 PM",
          website: null,
          garage_status: "operational",
          verification_status: "network_affiliated",
          data_source: "insurer_network_feed",
          last_verified_at: "2026-11-30T00:00:00Z",
          services: [],
          network_affiliations: [
            {
              id: "net-1",
              insurer_code: "BAJAJ",
              insurer_name: "Bajaj Allianz",
              network_status: "cashless_verified",
              cashless_verified_now: true,
              eligible_product_types: ["comprehensive"],
              vehicle_categories: ["four_wheeler"],
              effective_from: "2026-01-01T00:00:00Z",
              effective_to: null,
              verification_source: "insurer_api",
              last_verified_at: "2026-11-30T00:00:00Z",
            },
          ],
          cashless_eligible_for_query: true,
        },
      ],
    });

    renderWithProviders(<GaragesPage />);
    await waitFor(() => {
      expect(screen.getByText(/Apex Cashless Motors/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Cashless Verified/i)).toBeInTheDocument();
  });

  it("renders RoadsidePage with 112 emergency disclaimer and honest provider status", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/customer/roadside-assistance/services") {
        return {
          provider_mode: "unavailable",
          live_dispatch_available: false,
          services: [
            {
              service_type: "towing",
              display_name: "Vehicle Towing",
              description: "Flatbed towing",
              live_dispatch_available: false,
            },
          ],
          notice: "External roadside dispatch partner is not connected.",
        };
      }
      if (path === "/customer/emergency-contacts") {
        return {
          disclaimer: "Dial 112 immediately for life-threatening emergencies.",
          contacts: [
            {
              category: "local_emergency",
              label: "National Emergency Helpline",
              phone: "112",
              jurisdiction: "IN",
              source: "ERSS",
              last_verified_at: "2026-11-30T00:00:00Z",
              notes: null,
            },
          ],
        };
      }
      return [];
    });

    renderWithProviders(<RoadsidePage />);
    await waitFor(() => {
      expect(screen.getByText(/Dial 112 immediately/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/External roadside dispatch partner is not connected/i)).toBeInTheDocument();
  });

  it("renders SupportPage with tickets list and create form", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path.startsWith("/customer/support/tickets/tkt-1")) {
        return {
          id: "tkt-1",
          ticket_reference: "TKT-20261130-0001",
          category: "garage_repair_issue",
          subject: "Parts delay inquiry",
          description: "Waiting for parts ETA",
          status: "submitted",
          priority: "normal",
          assigned_team: null,
          preferred_contact_method: "in_app",
          related_claim_id: null,
          related_policy_id: null,
          related_vehicle_id: null,
          related_payment_id: null,
          resolution_summary: null,
          feedback_rating: null,
          feedback_comment: null,
          created_at: "2026-11-30T10:00:00Z",
          updated_at: "2026-11-30T10:00:00Z",
          resolved_at: null,
          messages: [
            {
              id: "msg-1",
              ticket_id: "tkt-1",
              sender_type: "customer",
              sender_reference: "cust-1",
              message: "Waiting for parts ETA",
              created_at: "2026-11-30T10:00:00Z",
            },
          ],
          attachments: [],
        };
      }
      if (path.startsWith("/customer/support/tickets")) {
        return [
          {
            id: "tkt-1",
            ticket_reference: "TKT-20261130-0001",
            category: "garage_repair_issue",
            subject: "Parts delay inquiry",
            status: "submitted",
            priority: "normal",
            assigned_team: null,
            preferred_contact_method: "in_app",
            related_claim_id: null,
            related_policy_id: null,
            related_vehicle_id: null,
            related_payment_id: null,
            resolution_summary: null,
            feedback_rating: null,
            created_at: "2026-11-30T10:00:00Z",
            updated_at: "2026-11-30T10:00:00Z",
            resolved_at: null,
          },
        ];
      }
      return [];
    });

    renderWithProviders(<SupportPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/Parts delay inquiry/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/Waiting for parts ETA/i)).toBeInTheDocument();
    });
  });
});
