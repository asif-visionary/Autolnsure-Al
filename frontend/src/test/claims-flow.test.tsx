import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "@/contexts/AuthContext";
import { ClaimDetailPage } from "@/pages/ClaimDetailPage";
import { ClaimsPage } from "@/pages/ClaimsPage";
import { ClaimWizardPage } from "@/pages/ClaimWizardPage";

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

describe("Phase 4 Claims UI & Tracking", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders ClaimsPage and ClaimDetailPage separating AI indicative vs authorized decision & settlement", async () => {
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
      if (path.startsWith("/customer/claims?")) {
        return Promise.resolve({
          items: [
            {
              id: "clm-1",
              claim_number: "CLM-2026-ABCD1234",
              vehicle_id: "v1",
              vehicle_display: "2024 Hyundai Creta (TN 09 AB 1234)",
              policy_id: "pol-1",
              masked_policy_number: "********9001",
              insurer_name: "ICICI Lombard",
              insurer_claim_reference: null,
              insurer_registration_status: "provider_unavailable",
              insurer_registration_notice:
                "Your claim has been received by AutoInsure AI. Insurer registration has not yet been confirmed.",
              claim_type: "accident_damage",
              customer_status: "under_review",
              accident_at: "2026-11-29T10:00:00Z",
              accident_timezone: "Asia/Kolkata",
              accident_type: "collision",
              accident_city: "Chennai",
              accident_state: "Tamil Nadu",
              eligibility_evaluation_status: "preliminary_eligible",
              customer_estimated_amount_paise: 2_500_000,
              currency: "INR",
              draft_step: 6,
              version: 2,
              has_pending_info_request: true,
              submitted_at: "2026-11-29T11:00:00Z",
              created_at: "2026-11-29T10:30:00Z",
              updated_at: "2026-11-29T11:00:00Z",
            },
          ],
          total_items: 1,
          page: 1,
          page_size: 20,
          total_pages: 1,
        });
      }
      if (path === "/customer/claims/clm-1/tracking") {
        return Promise.resolve({
          claim_id: "clm-1",
          claim_reference: "CLM-2026-ABCD1234",
          insurance_type: "motor",
          submitted_at: "2026-11-29T11:00:00Z",
          customer_visible_status: "under_review",
          status_label: "Claim Under Review",
          status_description: "Your claim and supporting documents are being reviewed.",
          last_verified_at: "2026-11-29T11:30:00Z",
          next_action_required: false,
          next_action_description: null,
          next_action_route: null,
          timeline: [
            {
              event_id: "ev-1",
              claim_id: "clm-1",
              claim_reference: "CLM-2026-ABCD1234",
              customer_visible_status: "submitted",
              status_label: "Claim Submitted",
              customer_visible_description: "Claim submitted successfully.",
              occurred_at: "2026-11-29T11:00:00Z",
              verified_at: "2026-11-29T11:00:00Z",
              source: "platform",
            },
          ],
          verified_decision: null,
          settlement_summary: null,
        });
      }
      if (path === "/customer/claims/clm-1") {
        return Promise.resolve({
          claim: {
            id: "clm-1",
            claim_number: "CLM-2026-ABCD1234",
            vehicle_id: "v1",
            vehicle_display: "2024 Hyundai Creta (TN 09 AB 1234)",
            policy_id: "pol-1",
            masked_policy_number: "********9001",
            insurer_name: "ICICI Lombard",
            insurer_claim_reference: null,
            insurer_registration_status: "provider_unavailable",
            insurer_registration_notice:
              "Your claim has been received by AutoInsure AI. Insurer registration has not yet been confirmed.",
            claim_type: "accident_damage",
            customer_status: "under_review",
            accident_at: "2026-11-29T10:00:00Z",
            accident_timezone: "Asia/Kolkata",
            accident_type: "collision",
            accident_city: "Chennai",
            accident_state: "Tamil Nadu",
            eligibility_evaluation_status: "preliminary_eligible",
            customer_estimated_amount_paise: 2_500_000,
            currency: "INR",
            draft_step: 6,
            version: 2,
            has_pending_info_request: true,
            submitted_at: "2026-11-29T11:00:00Z",
            created_at: "2026-11-29T10:30:00Z",
            updated_at: "2026-11-29T11:00:00Z",
          },
          accident_description: "Rear-ended at traffic junction.",
          accident_location_address: "Anna Salai, Chennai",
          accident_postal_code: "600002",
          accident_country: "IN",
          latitude: null,
          longitude: null,
          location_consent_granted: false,
          circumstances: null,
          third_party_details: null,
          eligibility_notes: null,
          declaration_accepted: true,
          declaration_version: "v1.0",
          declaration_accepted_at: "2026-11-29T11:00:00Z",
          damages: [],
          documents: [],
          open_info_requests_count: 1,
        });
      }
      if (path === "/customer/claims/clm-1/timeline") {
        return Promise.resolve([
          {
            id: "ev1",
            event_type: "claim_submitted",
            previous_status: "draft",
            new_status: "registration_pending",
            actor_type: "customer",
            description: "Claim CLM-2026-ABCD1234 submitted to AutoInsure AI.",
            source: "platform",
            provider_event_reference: null,
            created_at: "2026-11-29T11:00:00Z",
          },
        ]);
      }
      if (path === "/customer/claims/clm-1/information-requests") {
        return Promise.resolve([
          {
            id: "ir1",
            claim_id: "clm-1",
            request_reference: "REQ-2026-01",
            requested_by: "claims_officer",
            request_description: "Upload clearer chassis photograph.",
            requested_items: ["chassis_photo"],
            due_at: null,
            status: "open",
            created_at: "2026-11-29T12:00:00Z",
            closed_at: null,
            responses: [],
          },
        ]);
      }
      if (path === "/customer/claims/clm-1/assessments") {
        return Promise.resolve([
          {
            id: "as1",
            assessment_type: "ai_indicative",
            is_preliminary_ai: true,
            assessment_source: "xgboost_shap",
            assessment_status: "completed",
            assessed_amount_paise: 2_800_000,
            currency: "INR",
            summary_text: "Preliminary indicative estimate.",
            created_at: "2026-11-29T12:00:00Z",
            completed_at: "2026-11-29T12:00:00Z",
          },
        ]);
      }
      if (path === "/customer/claims/clm-1/decision") return Promise.resolve([]);
      if (path === "/customer/claims/clm-1/settlement") return Promise.resolve([]);
      return Promise.resolve([]);
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/claims"]}>
            <Routes>
              <Route path="/claims" element={<ClaimsPage />} />
              <Route path="/claims/:claimId" element={<ClaimDetailPage />} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("CLM-2026-ABCD1234")).toBeInTheDocument();
      expect(screen.getByText("Action Needed")).toBeInTheDocument();
    });

    const user = userEvent.setup({ delay: null });
    await user.click(screen.getByRole("link", { name: /View Claim/i }));
    await waitFor(() => {
      expect(screen.getByText("REQ-2026-01")).toBeInTheDocument();
      expect(screen.getByText("Indicative AI Only")).toBeInTheDocument();
      expect(
        screen.getByText(/Insurer registration has not yet been confirmed/i)
      ).toBeInTheDocument();
    });
    qc.clear();
  });

  it("renders ClaimWizardPage empty state honestly when customer has no registered vehicles", async () => {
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
        return Promise.resolve({ items: [], total_items: 0, page: 1, page_size: 20, total_pages: 1 });
      }
      if (path.startsWith("/customer/policies")) {
        return Promise.resolve({ items: [], total_items: 0, page: 1, page_size: 20, total_pages: 1 });
      }
      return Promise.resolve({});
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/claims/new"]}>
            <Routes>
              <Route path="/claims/new" element={<ClaimWizardPage />} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText(/No registered vehicles found/i)).toBeInTheDocument();
    });
    qc.clear();
  });
});
