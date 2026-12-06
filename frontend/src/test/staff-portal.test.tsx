import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { StaffLoginPage } from "@/pages/StaffLoginPage";
import { StaffPortalPage } from "@/pages/StaffPortalPage";

const mockApiRequest = vi.fn();
const mockUseAuth = vi.fn();

vi.mock("@/lib/api", () => ({
  apiRequest: (...args: unknown[]) => mockApiRequest(...args),
  ApiClientError: class extends Error {
    code = "API_ERROR";
    constructor(msg: string) {
      super(msg);
    }
  },
}));

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => mockUseAuth(),
}));

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({
    auth: {
      signInWithPassword: vi.fn().mockResolvedValue({ data: { session: null }, error: null }),
      mfa: { getAuthenticatorAssuranceLevel: vi.fn().mockResolvedValue({ data: null }) },
    },
  }),
}));

vi.mock("@/services/security/turnstileService", () => ({
  isTurnstileEnabled: () => false,
}));

function renderWithQuery(ui: React.ReactNode, initialPath = "/staff/overview") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/staff/login" element={ui} />
          <Route path="/staff/:section" element={ui} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Staff Portal UI & RBAC", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({
      session: { access_token: "test-token" },
      authContext: {
        user_id: "u1",
        role: "claims_officer",
        display_name: "Priya Sharma",
      },
      isOffline: false,
      signOut: vi.fn(),
      syncBackendSession: vi.fn(),
    });
  });

  it("renders StaffLoginPage without public registration", () => {
    renderWithQuery(<StaffLoginPage />, "/staff/login");
    expect(screen.getByText(/Staff Operations Portal/i)).toBeInTheDocument();
    expect(screen.getByText(/Public staff registration is disabled/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign In to Staff Portal/i })).toBeInTheDocument();
  });

  it("renders dynamic KPI cards and permission-filtered sidebar for Claims Officer", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "u1",
          employee_code: "EMP-101",
          full_name: "Priya Sharma",
          work_email: "priya@autoinsure.in",
          role: "claims_officer",
          role_display_name: "Claims Officer",
          department_id: null,
          department_name: "Motor Claims",
          designation_title: "Senior Officer",
          insurance_scope: "motor",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 5000000,
          mfa_required: false,
          mfa_enrolled: false,
          aal: "aal1",
          permissions: ["staff.dashboard.view", "tasks.read.own", "claims.read", "claims.decide"],
          allowed_modules: ["overview", "tasks", "claims"],
          last_login_at: null,
        };
      }
      if (path === "/staff/notifications") return [];
      if (path === "/staff/dashboard") {
        return {
          kpis: { assigned_tasks: 4, pending_reviews: 7, escalated_cases: 1, completed_today: 3 },
          assigned_tasks: [],
          pending_applications: [],
          recent_claims: [],
          urgent_cases: [],
          document_queue: [],
          fraud_alerts: [],
          recent_activity: [],
          upcoming_deadlines: [],
        };
      }
      return [];
    });

    renderWithQuery(<StaffPortalPage />, "/staff/overview");

    await waitFor(() => {
      expect(screen.getByText("Assigned Tasks")).toBeInTheDocument();
      expect(screen.getByText("4")).toBeInTheDocument();
      expect(screen.getByText("7")).toBeInTheDocument();
    });

    // Authorized sidebar items present, unauthorized Finance/Admin items hidden
    expect(screen.getByRole("link", { name: "Claim Management" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Finance" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Staff Provisioning" })).not.toBeInTheDocument();
  });

  it("shows Permission Denied when navigating directly to an unauthorized workspace", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "u1",
          employee_code: "EMP-102",
          full_name: "Support Exec",
          work_email: "sup@autoinsure.in",
          role: "customer_support",
          role_display_name: "Customer Support Executive",
          department_id: null,
          department_name: "Support",
          designation_title: null,
          insurance_scope: "all",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: false,
          mfa_enrolled: false,
          aal: "aal1",
          permissions: ["staff.dashboard.view", "support.read"],
          allowed_modules: ["overview", "support"],
          last_login_at: null,
        };
      }
      return [];
    });

    renderWithQuery(<StaffPortalPage />, "/staff/finance");

    await waitFor(() => {
      expect(screen.getByText("Permission Denied")).toBeInTheDocument();
    });
  });

  it("supports switching Motor / Health / Life claim tabs in Claims Management", async () => {
    const user = userEvent.setup();
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "u1",
          employee_code: "EMP-101",
          full_name: "Priya Sharma",
          work_email: "priya@autoinsure.in",
          role: "claims_officer",
          role_display_name: "Claims Officer",
          department_id: null,
          department_name: "Claims",
          designation_title: null,
          insurance_scope: "all",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: false,
          mfa_enrolled: false,
          aal: "aal1",
          permissions: ["staff.dashboard.view", "claims.read", "claims.decide"],
          allowed_modules: ["overview", "claims"],
          last_login_at: null,
        };
      }
      if (path.startsWith("/staff/claims")) return [];
      return [];
    });

    renderWithQuery(<StaffPortalPage />, "/staff/claims");

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Health Claims" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("tab", { name: "Health Claims" }));
    await waitFor(() => {
      expect(mockApiRequest).toHaveBeenCalledWith(
        expect.stringContaining("/staff/claims?insurance_type=health")
      );
    });
  });

  it("displays assigned motor claims in My Tasks Assigned Claims Queue", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "u1",
          employee_code: "EMP-101",
          full_name: "Priya Sharma",
          work_email: "priya@autoinsure.in",
          role: "claims_officer",
          role_display_name: "Claims Officer",
          department_id: null,
          department_name: "Motor Claims",
          designation_title: null,
          insurance_scope: "motor",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: false,
          mfa_enrolled: false,
          aal: "aal1",
          permissions: ["staff.dashboard.view", "tasks.read.own", "claims.read"],
          allowed_modules: ["overview", "tasks", "claims"],
          last_login_at: null,
        };
      }
      if (path === "/staff/assignments") {
        return [
          {
            id: "asg-1",
            claim_id: "clm-1",
            claim_reference: "CLM-2026-100001",
            insurance_type: "motor",
            vehicle_registration: "TN09AB1234",
            incident_date: "2026-12-06T10:00:00Z",
            assignment_status: "assigned",
            claim_status: "submitted",
            priority: "medium",
            assigned_at: "2026-12-06T10:05:00Z",
          },
        ];
      }
      return [];
    });

    renderWithQuery(<StaffPortalPage />, "/staff/tasks");

    await waitFor(() => {
      expect(screen.getByText("Assigned Claims Queue")).toBeInTheDocument();
      expect(screen.getByText("CLM-2026-100001")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Accept" })).toBeInTheDocument();
  });

  it("renders two-panel Document Verification UI and allows field review", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "u2",
          employee_code: "EMP-202",
          full_name: "Ananya Verma",
          work_email: "ananya@autoinsure.in",
          role: "document_verifier",
          role_display_name: "Document Verification Officer",
          department_id: null,
          department_name: "Document Ops",
          designation_title: null,
          insurance_scope: "all",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: false,
          mfa_enrolled: false,
          aal: "aal1",
          permissions: ["staff.dashboard.view", "documents.read", "documents.verify"],
          allowed_modules: ["overview", "documents"],
          last_login_at: null,
        };
      }
      if (path === "/staff/documents/verification-queue") {
        return [
          {
            id: "doc-1",
            customer_id: "cust-1",
            claim_id: "clm-1",
            policy_id: null,
            document_type: "driving_licence",
            original_filename: "dl_front.png",
            mime_type: "image/png",
            verification_status: "pending",
            ocr_status: "completed",
            ocr_confidence: 0.94,
            duplicate_alert: false,
            inconsistency_alert: false,
            created_at: "2026-12-06T10:00:00Z",
          },
        ];
      }
      if (path === "/staff/documents/doc-1/review") {
        return {
          document: {
            id: "doc-1",
            customer_id: "cust-1",
            claim_id: "clm-1",
            policy_id: null,
            document_type: "driving_licence",
            original_filename: "dl_front.png",
            mime_type: "image/png",
            verification_status: "pending",
            ocr_status: "completed",
            ocr_confidence: 0.94,
            duplicate_alert: false,
            inconsistency_alert: false,
            created_at: "2026-12-06T10:00:00Z",
          },
          raw_ocr_text_redacted: "DRIVING LICENCE\nDL No: ****2345\nName: ARJUN KUMAR",
          ocr_provider: "paddleocr",
          ocr_model_version: "paddleocr-3.7.0",
          page_count: 1,
          processing_duration_ms: 42,
          fields: [
            {
              id: "fld-1",
              field_name: "driving_licence_number",
              extracted_value: "****2345",
              data_type: "string",
              confidence: 0.95,
              page_number: 1,
              extraction_method: "regex",
              validation_status: "valid",
              review_status: "pending",
            },
          ],
          missing_fields: [],
          inconsistency_reasons: [],
          corrections: [],
          notes: [],
        };
      }
      return [];
    });

    renderWithQuery(<StaffPortalPage />, "/staff/documents");

    await waitFor(() => {
      expect(screen.getByText("Document Verification Queue")).toBeInTheDocument();
      expect(screen.getByText("dl_front.png")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("dl_front.png"));

    await waitFor(() => {
      expect(screen.getByText("Document & Redacted OCR Text")).toBeInTheDocument();
      expect(screen.getByText("Extracted Fields & Verification")).toBeInTheDocument();
      expect(screen.getByText("driving_licence_number")).toBeInTheDocument();
      expect(screen.getByText("****2345")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Accept" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Correct" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
  });

  it("renders Motor Claim ML Assessment cards inside Staff Claim Detail", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "u3",
          employee_code: "EMP-303",
          full_name: "Rohan Mehta",
          work_email: "rohan@autoinsure.in",
          role: "claims_officer",
          role_display_name: "Claims Officer",
          department_id: null,
          department_name: "Motor Claims",
          designation_title: null,
          insurance_scope: "motor",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 1000000,
          mfa_required: false,
          mfa_enrolled: false,
          aal: "aal1",
          permissions: ["staff.dashboard.view", "claims.read", "claims.decide"],
          allowed_modules: ["overview", "claims"],
          last_login_at: null,
        };
      }
      if (path.startsWith("/staff/claims?")) {
        return [
          {
            id: "clm-ml-1",
            insurance_type: "motor",
            claim_reference: "CLM-ML-001",
            customer_id: "cust-1",
            policy_id: "pol-1",
            accident_type: "collision",
            internal_status: "submitted",
            customer_status: "submitted",
            customer_estimated_amount_paise: 4500000,
            latest_prediction_paise: 4200000,
            fraud_review_flagged: false,
            submitted_at: "2026-12-06T10:00:00Z",
            created_at: "2026-12-06T10:00:00Z",
          },
        ];
      }
      if (path.startsWith("/staff/claims/clm-ml-1")) {
        return {
          id: "clm-ml-1",
          insurance_type: "motor",
          claim_reference: "CLM-ML-001",
          customer_id: "cust-1",
          customer_name: "Arjun Kumar",
          policy_id: "pol-1",
          policy_number_masked: "****1234",
          internal_status: "submitted",
          customer_status: "submitted",
          summary_details: { description: "Bumper collision" },
          financial_details: { customer_estimated_amount_paise: 4500000 },
          advisory_ai_estimate: null,
          fraud_indicator: null,
          documents: [],
          timeline: [],
          notes: [],
          audit_trail: [],
        };
      }
      if (path === "/staff/motor/claims/clm-ml-1/assessment") {
        return {
          claim_overview: {
            claim_id: "clm-ml-1",
            claim_reference: "CLM-ML-001",
            submitted_at: "2026-12-06T10:00:00Z",
            customer_reference: "cust-1",
            claim_status: "submitted",
            assignment_status: "assigned",
            incident_date: "2026-12-06T10:00:00Z",
            incident_category: "collision",
            description: "Bumper collision",
          },
          vehicle_info: {
            registration_number: "TN09AB1234",
            make: "Maruti",
            model: "Swift",
            vehicle_category: "private_car",
            manufacturing_year: 2022,
            fuel_type: "petrol",
            vin_masked: "****1234",
          },
          policy_info: {
            policy_number_masked: "****1234",
            insurer_name: "AutoInsure Motor",
            policy_type: "comprehensive",
            status: "active",
            effective_from: "2026-01-01T00:00:00Z",
            effective_to: "2026-12-31T23:59:59Z",
            valid_on_incident_date: true,
            idv_paise: 55000000,
            compulsory_deductible_paise: 100000,
            voluntary_deductible_paise: 0,
          },
          incident_details: {},
          documents_and_ocr: [],
          ml_assessment: {},
          fraud_investigation: null,
          financial_summary: {
            customer_estimated_amount_paise: 4500000,
            predicted_claim_amount_paise: 4200000,
            estimated_reserve_paise: 4200000,
            policy_idv_paise: 55000000,
            compulsory_deductible_paise: 100000,
            notice: "Estimates are non-binding; not an approved settlement.",
          },
          current_assessment: null,
          assessment_history: [],
        };
      }
      if (path === "/staff/motor/decisions") {
        return {
          metrics: {
            pending_decisions: 1,
            awaiting_review: 1,
            returned_for_clarification: 0,
            referred_to_insurer: 0,
            decisions_recorded: 0,
            escalated_decisions: 0,
          },
          items: [],
        };
      }
      if (path === "/staff/motor/claims/clm-ml-1/decision-review") {
        return {
          claim_overview: {},
          assessment: null,
          policy_info: {},
          ml_assessment: {},
          fraud_investigation: null,
          reviewer_authority_limit_paise: 10000000,
          maker_checker_threshold_paise: 5000000,
          current_decision: null,
          decision_history: [],
        };
      }
      if (path === "/motor/claims/clm-ml-1/ml-results") {
        return {
          claim_id: "clm-ml-1",
          advisory_label: "AI-generated assessment — human review required.",
          latest_job: {
            id: "job-1",
            claim_id: "clm-ml-1",
            job_status: "COMPLETED",
            claim_prediction_status: "COMPLETED",
            fraud_assessment_status: "COMPLETED",
            reserve_estimation_status: "COMPLETED",
            attempt_count: 1,
            duration_ms: 45,
            error_code: null,
            safe_error_message: null,
            missing_fields: [],
            requested_at: "2026-12-06T10:00:00Z",
            started_at: "2026-12-06T10:00:00Z",
            completed_at: "2026-12-06T10:00:00Z",
          },
          prediction: {
            id: "pred-1",
            claim_id: "clm-ml-1",
            processing_job_id: "job-1",
            predicted_claim_amount_paise: 4200000,
            lower_estimate_paise: 3500000,
            upper_estimate_paise: 4900000,
            currency: "INR",
            uncertainty_metadata: {},
            execution_status: "COMPLETED",
            prediction_timestamp: "2026-12-06T10:00:00Z",
            feature_schema_version: "v1",
            model_version: "v1.0.0-synth",
            disclaimer: "Indicative only",
          },
          fraud_assessment: {
            id: "frd-1",
            claim_id: "clm-ml-1",
            processing_job_id: "job-1",
            score_type: "anomaly_and_rule_indicator",
            risk_score: 0.12,
            risk_category: "LOW",
            risk_indicators: ["No elevated rule anomalies detected"],
            explanation_metadata: {},
            execution_status: "COMPLETED",
            assessment_timestamp: "2026-12-06T10:00:00Z",
            human_review_status: "pending",
            model_version: "v1.0.0-iforest-rules",
          },
          reserve_estimate: {
            id: "res-1",
            claim_id: "clm-ml-1",
            processing_job_id: "job-1",
            estimated_reserve_paise: 4200000,
            lower_bound_paise: 3360000,
            upper_bound_paise: 5040000,
            currency: "INR",
            estimation_method: "deterministic_rule",
            methodology_version: "deterministic_reserve_v1",
            assumptions: [],
            input_reference: {},
            execution_status: "COMPLETED",
            estimation_timestamp: "2026-12-06T10:00:00Z",
          },
          review_history: [],
        };
      }
      return [];
    });

    renderWithQuery(<StaffPortalPage />, "/staff/claims");

    await waitFor(() => {
      expect(screen.getByText("CLM-ML-001")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("CLM-ML-001"));

    await waitFor(() => {
      expect(screen.getByText("Motor Claim ML Assessment")).toBeInTheDocument();
      expect(screen.getByText("AI-generated assessment — human review required.")).toBeInTheDocument();
      expect(screen.getByText("Claim Prediction")).toBeInTheDocument();
      expect(screen.getByText("Fraud Risk")).toBeInTheDocument();
      expect(screen.getByText("Reserve Estimate")).toBeInTheDocument();
      expect(screen.getByText("Claims Officer Structured Assessment")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Save Assessment Draft" })).toBeInTheDocument();
      expect(screen.getByText("Authorised Claim Decisions")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Save Decision Draft" })).toBeInTheDocument();
    });
  });

  it("renders Fraud Investigation Queue and Note Editor workspace", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "fa-1",
          employee_code: "EMP-404",
          full_name: "Meera Nair",
          work_email: "meera@autoinsure.in",
          role: "fraud_investigator",
          role_display_name: "Fraud and Risk Analyst",
          department_id: null,
          department_name: "SIU Fraud",
          designation_title: null,
          insurance_scope: "all",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: false,
          mfa_enrolled: false,
          aal: "aal1",
          permissions: ["staff.dashboard.view", "fraud.read", "fraud.investigate"],
          allowed_modules: ["overview", "fraud"],
          last_login_at: null,
        };
      }
      if (path.startsWith("/staff/fraud/investigations?")) {
        return {
          metrics: {
            my_active: 1,
            new_count: 1,
            under_investigation: 0,
            additional_evidence_required: 0,
            escalated: 0,
            completed: 0,
            unassigned: 0,
          },
          investigations: [
            {
              id: "inv-1",
              investigation_reference: "FRD-INV-1001",
              claim_id: "clm-1",
              claim_reference: "CLM-FRD-001",
              fraud_assessment_id: "fa-as-1",
              assigned_analyst_id: "fa-1",
              assigned_analyst_name: "Meera Nair",
              risk_category: "HIGH",
              score_type: "anomaly_and_rule_indicator",
              risk_score: 0.78,
              model_version: "v1.0.0-iforest-rules",
              investigation_priority: "high",
              investigation_status: "ASSIGNED",
              assignment_status: "ASSIGNED",
              trigger_type: "ml_high_risk",
              created_at: "2026-12-06T10:00:00Z",
              updated_at: "2026-12-06T10:00:00Z",
              completed_at: null,
            },
          ],
        };
      }
      if (path === "/staff/fraud/investigations") {
        return {
          metrics: {
            my_active: 1,
            new_count: 1,
            under_investigation: 0,
            additional_evidence_required: 0,
            escalated: 0,
            completed: 0,
            unassigned: 0,
          },
          investigations: [
            {
              id: "inv-1",
              investigation_reference: "FRD-INV-1001",
              claim_id: "clm-1",
              claim_reference: "CLM-FRD-001",
              fraud_assessment_id: "fa-as-1",
              assigned_analyst_id: "fa-1",
              assigned_analyst_name: "Meera Nair",
              risk_category: "HIGH",
              score_type: "anomaly_and_rule_indicator",
              risk_score: 0.78,
              model_version: "v1.0.0-iforest-rules",
              investigation_priority: "high",
              investigation_status: "ASSIGNED",
              assignment_status: "ASSIGNED",
              trigger_type: "ml_high_risk",
              created_at: "2026-12-06T10:00:00Z",
              updated_at: "2026-12-06T10:00:00Z",
              completed_at: null,
            },
          ],
        };
      }
      if (path === "/staff/fraud/investigations/inv-1") {
        return {
          investigation: {
            id: "inv-1",
            investigation_reference: "FRD-INV-1001",
            claim_id: "clm-1",
            claim_reference: "CLM-FRD-001",
            fraud_assessment_id: "fa-as-1",
            assigned_analyst_id: "fa-1",
            assigned_analyst_name: "Meera Nair",
            risk_category: "HIGH",
            score_type: "anomaly_and_rule_indicator",
            risk_score: 0.78,
            model_version: "v1.0.0-iforest-rules",
            investigation_priority: "high",
            investigation_status: "ASSIGNED",
            assignment_status: "ASSIGNED",
            trigger_type: "ml_high_risk",
            created_at: "2026-12-06T10:00:00Z",
            updated_at: "2026-12-06T10:00:00Z",
            completed_at: null,
          },
          advisory_label: "AI-generated fraud indicators — Investigation required.",
          claim_info: {
            claim_reference: "CLM-FRD-001",
            customer_reference: "cust1234…",
            vehicle_registration: "TN09AB1234",
            vehicle_make_model: "Hyundai Creta (2023)",
            policy_reference: "****1234",
            incident_date: "2026-12-06T10:00:00Z",
            incident_location: "Guindy, Chennai",
            incident_description: "Front collision",
            submitted_at: "2026-12-06T10:00:00Z",
            claim_status: "submitted",
          },
          ml_fraud_assessment: {
            id: "fa-as-1",
            score_type: "anomaly_and_rule_indicator",
            risk_score: 0.78,
            risk_category: "HIGH",
            model_name: "motor_fraud_anomaly_detector",
            model_version: "v1.0.0-iforest-rules",
            assessment_timestamp: "2026-12-06T10:00:00Z",
            indicators: ["High claim-to-IDV ratio (90%)"],
            explanation_metadata: {},
            execution_status: "COMPLETED",
          },
          prediction_and_reserve: {
            predicted_claim_amount_paise: 4200000,
            prediction_model_version: "v1.0.0-synth",
            prediction_status: "COMPLETED",
            estimated_reserve_paise: 4200000,
            reserve_methodology_version: "deterministic_reserve_v1",
            reserve_status: "COMPLETED",
            notice: "Indicative only",
          },
          supporting_documents: [],
          evidence: [],
          notes: [
            {
              id: "note-1",
              investigation_id: "inv-1",
              claim_reference: "CLM-FRD-001",
              author_user_id: "fa-1",
              note_category: "Initial Review",
              investigation_summary: "Persisted note from PostgreSQL.",
              observations: "Reviewing repair estimate.",
              evidence_reviewed: "",
              identified_inconsistencies: "",
              potential_risk_indicators: "",
              supporting_document_refs: [],
              additional_evidence_required: "",
              recommended_next_action: "",
              note_status: "submitted",
              parent_note_id: null,
              is_ai_assisted_draft: false,
              save_status: "persisted",
              created_at: "2026-12-06T10:05:00Z",
              updated_at: "2026-12-06T10:05:00Z",
            },
          ],
          events: [],
          outcomes: [],
        };
      }
      return [];
    });

    renderWithQuery(<StaffPortalPage />, "/staff/fraud");

    await waitFor(() => {
      expect(screen.getByText("Fraud Investigation Queue")).toBeInTheDocument();
      expect(screen.getByText("FRD-INV-1001 • CLM-FRD-001")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Open Investigation" }));

    await waitFor(() => {
      expect(screen.getByText("Investigation Notes Editor")).toBeInTheDocument();
      expect(screen.getByText("Persisted note from PostgreSQL.")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: "Submit Investigation Note" })).toBeInTheDocument();
  });
});
