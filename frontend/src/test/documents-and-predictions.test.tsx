import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { ClaimIntelligenceSection } from "@/components/claims/ClaimIntelligenceSection";
import { DocumentsPage } from "@/pages/DocumentsPage";

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    session: { access_token: "test-token" },
    user: { id: "cust-1", email: "test@example.com" },
    authContext: {
      user_id: "cust-1",
      email: "test@example.com",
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
  }),
}));

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Phase 5 Documents & AI Claim Prediction UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders DocumentsPage with classification mismatch warning", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(
          JSON.stringify({
            items: [
              {
                id: "doc-1",
                claim_id: null,
                vehicle_id: null,
                policy_id: null,
                document_type: "policy_pdf",
                original_filename: "my_rc.pdf",
                content_type: "application/pdf",
                file_size: 20480,
                page_count: 1,
                upload_status: "uploaded",
                processing_status: "review_required",
                verification_status: "mismatch_detected",
                malware_scan_status: "scan_skipped_unconfigured",
                predicted_document_type: "rc_book",
                classification_confidence: 0.85,
                classification_mismatch: true,
                retention_locked: false,
                uploaded_at: "2026-11-30T10:00:00Z",
                created_at: "2026-11-30T10:00:00Z",
                updated_at: "2026-11-30T10:00:00Z",
              },
            ],
            total_items: 1,
            page: 1,
            page_size: 50,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    render(wrap(<DocumentsPage />));
    await waitFor(() => {
      expect(screen.getByText("my_rc.pdf")).toBeInTheDocument();
    });
    expect(screen.getByText(/Automated check detected "rc book"/i)).toBeInTheDocument();
  });

  it("renders ClaimIntelligenceSection checklist, AI estimate, uncertainty range and disclaimer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("document-checklist")) {
          return new Response(
            JSON.stringify({
              claim_id: "clm-1",
              missing_required_count: 1,
              satisfied_required_count: 1,
              total_required_count: 2,
              items: [
                {
                  id: "req-1",
                  requirement_type: "repair_estimate",
                  title: "Repair Estimate",
                  description: "Garage repair estimate.",
                  reason: "Repair estimate is required for this claim.",
                  required: true,
                  status: "missing",
                  source_rule: "RULE_STANDARD_REPAIR_ESTIMATE",
                  linked_document_id: null,
                  satisfied_at: null,
                },
              ],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(
          JSON.stringify([
            {
              prediction_id: "pred-1",
              claim_id: "clm-1",
              prediction_status: "completed",
              predicted_amount_paise: 4_250_000,
              lower_estimate_paise: 3_400_000,
              upper_estimate_paise: 5_100_000,
              currency: "INR",
              model_version: "v1.0.0-synth",
              algorithm: "xgboost",
              is_stale: false,
              predicted_at: "2026-11-30T10:05:00Z",
              created_at: "2026-11-30T10:05:00Z",
              customer_readable_summary:
                "Your indicative estimate considers reported incident category and vehicle category.",
              disclaimer:
                "This is an AI-generated indicative estimate based on the information currently provided.",
              explanation_method: "shap_tree",
              explanation_status: "completed",
              top_factors: [
                {
                  feature_name: "accident_type",
                  customer_label: "Reported incident category",
                  direction: "increases_estimate",
                  magnitude_inr: 6500,
                },
              ],
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    render(wrap(<ClaimIntelligenceSection claimId="clm-1" />));
    await waitFor(() => {
      expect(screen.getByText("Repair Estimate")).toBeInTheDocument();
    });
    expect(screen.getByText(/AI Indicative Only/i)).toBeInTheDocument();
    expect(screen.getByText(/Estimated 80% uncertainty range/i)).toBeInTheDocument();
    expect(screen.getByText(/This is an AI-generated indicative estimate/i)).toBeInTheDocument();
    expect(screen.getByText("Reported incident category")).toBeInTheDocument();
  });
});
