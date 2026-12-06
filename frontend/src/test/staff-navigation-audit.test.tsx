import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { StaffPortalPage } from "@/pages/StaffPortalPage";

const mockApiRequest = vi.fn();
const mockUseAuth = vi.fn();

vi.mock("@/lib/api", () => ({
  apiRequest: (...args: unknown[]) => mockApiRequest(...args),
  ApiClientError: class extends Error {
    constructor(msg: string) {
      super(msg);
    }
  },
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => mockUseAuth(),
}));

const CLAIMS_OFFICER_PROFILE = {
  user_id: "co-1",
  employee_code: "STF-CLM-001",
  full_name: "Meera Krishnan",
  work_email: "demo.claimsofficer@example.com",
  role: "claims_officer",
  role_display_name: "Claims Officer",
  department_id: null,
  department_name: "Claims Operations",
  designation_title: "Claims Officer",
  insurance_scope: "all",
  employment_status: "active",
  account_status: "active",
  underwriting_authority_limit_paise: 0,
  claims_authority_limit_paise: 10000000,
  mfa_required: false,
  mfa_enrolled: false,
  aal: "aal1",
  permissions: [
    "staff.dashboard.view",
    "tasks.read.own",
    "tasks.write.own",
    "claims.read",
    "claims.decide",
    "claims.escalate",
    "documents.read",
    "copilot.use",
    "reports.read",
  ],
  allowed_modules: ["overview", "claims", "documents", "reports"],
  last_login_at: null,
};

function renderStaffRoutes(initialPath: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/staff" element={<StaffPortalPage defaultSection="overview" />} />
          <Route path="/staff/claims/assigned" element={<StaffPortalPage defaultSection="claims-assigned" />} />
          <Route path="/staff/claims/new" element={<StaffPortalPage defaultSection="claims-new" />} />
          <Route path="/staff/claims/in-review" element={<StaffPortalPage defaultSection="claims-in-review" />} />
          <Route path="/staff/claims/pending-information" element={<StaffPortalPage defaultSection="claims-pending-info" />} />
          <Route path="/staff/claims/completed" element={<StaffPortalPage defaultSection="claims-completed" />} />
          <Route path="/staff/documents/verification" element={<StaffPortalPage defaultSection="documents-verification" />} />
          <Route path="/staff/claims/ai-assessment" element={<StaffPortalPage defaultSection="claims-ai-assessment" />} />
          <Route path="/staff/claims/amount-prediction" element={<StaffPortalPage defaultSection="claims-amount-prediction" />} />
          <Route path="/staff/claims/damage-assessment" element={<StaffPortalPage defaultSection="claims-damage-assessment" />} />
          <Route path="/staff/claims/estimation-explanation" element={<StaffPortalPage defaultSection="claims-estimation-explanation" />} />
          <Route path="/staff/claims/decision-queue" element={<StaffPortalPage defaultSection="claims-decision-queue" />} />
          <Route path="/staff/claims/history" element={<StaffPortalPage defaultSection="claims-history" />} />
          <Route path="/staff/claims/:claimId" element={<StaffPortalPage defaultSection="claim-detail" />} />
          <Route path="/staff/:section" element={<StaffPortalPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Staff Portal Navigation Audit & Unique Routes", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({
      session: { access_token: "tok" },
      authContext: { user_id: "co-1", role: "claims_officer", display_name: "Meera Krishnan" },
      isOffline: false,
      signOut: vi.fn(),
    });
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") return CLAIMS_OFFICER_PROFILE;
      if (path === "/staff/notifications") return [];
      if (path === "/staff/assignments") {
        return [
          {
            id: "a1",
            claim_id: "c-101",
            claim_reference: "CLM-DEMO-001",
            insurance_type: "motor",
            assignment_status: "in_progress",
            priority: "high",
            assigned_at: "2026-12-06T10:00:00Z",
          },
        ];
      }
      if (path === "/staff/claims" || path.startsWith("/staff/claims?")) {
        return [
          {
            id: "c-101",
            claim_reference: "CLM-DEMO-001",
            insurance_type: "motor",
            customer_id: "u1-customer",
            policy_id: "p1",
            accident_type: "collision",
            internal_status: "submitted",
            customer_status: "submitted",
            customer_estimated_amount_paise: 1500000,
            latest_prediction_paise: 1400000,
            fraud_review_flagged: false,
            submitted_at: "2026-12-06T09:00:00Z",
            created_at: "2026-12-06T09:00:00Z",
          },
        ];
      }
      if (path === "/staff/claims/c-101") {
        return {
          claim: {
            id: "c-101",
            claim_number: "CLM-DEMO-001",
            claim_type: "accident_damage",
            internal_status: "submitted",
            customer_status: "submitted",
            accident_type: "collision",
            customer_estimated_amount_paise: 1500000,
            submitted_at: "2026-12-06T09:00:00Z",
            updated_at: "2026-12-06T09:30:00Z",
          },
          customer: { id: "u1", display_name: "Aarav Sundaram" },
          policy: { id: "p1", policy_number: "POL-DEMO-01", insurer_name: "AutoInsure Motor", policy_type: "comprehensive", status: "active" },
          documents: [],
          events: [
            {
              id: "ev-1",
              event_type: "claim.submitted",
              previous_status: null,
              new_status: "submitted",
              actor_type: "customer",
              description: "Claim submitted",
              created_at: "2026-12-06T09:00:00Z",
            },
          ],
          notes: [],
        };
      }
      if (path === "/motor/claims/c-101/ml-results") {
        return {
          claim_id: "c-101",
          ml_status: "completed",
          prediction: {
            predicted_amount_paise: 1400000,
            model_version: "v1.2.0",
            status: "completed",
            predicted_at: "2026-12-06T09:15:00Z",
            explanation: null,
          },
          fraud_assessment: null,
          reserve_estimate: null,
        };
      }
      if (path === "/staff/motor/decisions") {
        return {
          items: [
            {
              claim_id: "c-101",
              claim_number: "CLM-DEMO-001",
              internal_status: "decision_pending",
              assessment_reference: "ASSESS-1",
              assessment_status: "COMPLETED",
              document_verification_status: "verified",
              fraud_status: "clear",
              decision_eligibility: "ELIGIBLE",
              latest_decision_status: null,
            },
          ],
          authority_limit_paise: 10000000,
        };
      }
      if (path === "/staff/documents/verification-queue" || path === "/staff/documents") return [];
      return {};
    });
  });

  const routeCases: [string, string][] = [
    ["/staff/claims/assigned", "Assigned Claims"],
    ["/staff/claims", "Claim Management"],
    ["/staff/claims/new", "New Claims"],
    ["/staff/claims/in-review", "In Review"],
    ["/staff/claims/pending-information", "Pending Information"],
    ["/staff/claims/completed", "Completed Claims"],
    ["/staff/documents/verification", "Document Verification"],
    ["/staff/claims/ai-assessment", "AI Claim Assessment"],
    ["/staff/claims/amount-prediction", "Claim Amount Prediction"],
    ["/staff/claims/damage-assessment", "Damage Assessment"],
    ["/staff/claims/estimation-explanation", "Estimation Explanation"],
    ["/staff/claims/decision-queue", "Claim Decision Queue"],
    ["/staff/claims/history", "Claim History"],
  ];

  it.each(routeCases)("renders unique route %s with heading %s", async (path, expectedTitle) => {
    renderStaffRoutes(path);
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: expectedTitle })).toBeInTheDocument();
    });
  });

  it("navigates between sidebar items, expands parent submenu, and opens dynamic claim detail", async () => {
    renderStaffRoutes("/staff/claims");
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Claim Management" })).toBeInTheDocument();
    });

    const toggleBtn = await screen.findByRole("button", { name: /Toggle Claim Management submenu/i });
    fireEvent.click(toggleBtn);
    const assignedLink = await screen.findByRole("link", { name: "Assigned Claims" });
    fireEvent.click(assignedLink);

    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Assigned Claims" })).toBeInTheDocument();
      expect(screen.getByText("CLM-DEMO-001")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("link", { name: "View Claim" }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: "Claim Details" })).toBeInTheDocument();
      expect(screen.getByText(/POL-DEMO-01/)).toBeInTheDocument();
    });
  });

  it("enforces claims.decide RBAC on direct URL access to Claim Decision Queue", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          ...CLAIMS_OFFICER_PROFILE,
          role: "document_verifier",
          role_display_name: "Document Verification Officer",
          permissions: ["staff.dashboard.view", "documents.read", "documents.verify", "claims.read"],
        };
      }
      return [];
    });

    renderStaffRoutes("/staff/claims/decision-queue");
    await waitFor(() => {
      expect(screen.getByText("Permission Denied")).toBeInTheDocument();
    });
  });
});
