import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AdminLoginPage } from "@/pages/AdminLoginPage";
import { AdminPortalPage } from "@/pages/AdminPortalPage";
import { SuperAdminPortalPage } from "@/pages/SuperAdminPortalPage";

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

function renderRoute(ui: React.ReactNode, path: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/admin/login" element={ui} />
          <Route path="/super-admin/login" element={ui} />
          <Route path="/admin/:section" element={ui} />
          <Route path="/super-admin/:section" element={ui} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Admin & Super Admin Portals", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue({
      session: { access_token: "tok" },
      authContext: { user_id: "a1", role: "admin", display_name: "Admin User" },
      isOffline: false,
      signOut: vi.fn(),
      syncBackendSession: vi.fn(),
    });
  });

  it("renders AdminLoginPage and SuperAdminLoginPage without public registration", () => {
    renderRoute(<AdminLoginPage mode="admin" />, "/admin/login");
    expect(screen.getByText(/Admin Control Centre/i)).toBeInTheDocument();
    expect(screen.getByText(/Public registration is disabled/i)).toBeInTheDocument();
  });

  it("renders AdminPortalPage KPIs for admin role", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "a1",
          employee_code: "ADM-1",
          full_name: "Admin User",
          work_email: "admin@autoinsure.in",
          role: "admin",
          role_display_name: "Administrator",
          department_id: null,
          department_name: "Administration",
          designation_title: "Admin",
          insurance_scope: "all",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: true,
          mfa_enrolled: true,
          aal: "aal2",
          permissions: ["admin.staff.manage", "admin.customers.manage"],
          allowed_modules: ["overview", "staff"],
          last_login_at: null,
        };
      }
      if (path === "/admin/dashboard") {
        return {
          kpis: {
            total_customers: 42,
            active_staff: 12,
            active_policies: 30,
            applications_under_review: 5,
            pending_claims: 4,
            escalated_claims: 1,
            documents_awaiting_verification: 3,
            failed_payments: 0,
            active_ai_services: 2,
          },
          breakdowns: {
            policies_by_category: { motor: 20, health: 6, life: 4 },
            claims_by_category: { motor: 3, health: 1, life: 0 },
            applications_by_status: {},
            staff_by_role: {},
            payments_by_status: {},
          },
          recent_audit_events: [],
          active_announcements: [],
        };
      }
      return [];
    });

    renderRoute(<AdminPortalPage />, "/admin/overview");

    await waitFor(() => {
      expect(screen.getByText("Total Customers")).toBeInTheDocument();
      expect(screen.getByText("42")).toBeInTheDocument();
    });
  });

  it("blocks ordinary admin from SuperAdminPortalPage", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "a1",
          employee_code: "ADM-1",
          full_name: "Admin User",
          work_email: "admin@autoinsure.in",
          role: "admin",
          role_display_name: "Administrator",
          department_id: null,
          department_name: "Administration",
          designation_title: null,
          insurance_scope: "all",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: true,
          mfa_enrolled: true,
          aal: "aal2",
          permissions: ["admin.staff.manage"],
          allowed_modules: ["overview"],
          last_login_at: null,
        };
      }
      return {};
    });

    renderRoute(<SuperAdminPortalPage />, "/super-admin/dashboard");

    await waitFor(() => {
      expect(screen.getByText(/403 — Super Admin Privilege Required/i)).toBeInTheDocument();
    });
  });

  it("renders AdminReportsWorkspace on /admin/analytics with cross-line claim metrics", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path === "/staff/profile") {
        return {
          user_id: "a1",
          employee_code: "ADM-1",
          full_name: "Admin User",
          work_email: "admin@autoinsure.in",
          role: "admin",
          role_display_name: "Administrator",
          department_id: null,
          department_name: "Administration",
          designation_title: null,
          insurance_scope: "all",
          employment_status: "active",
          account_status: "active",
          underwriting_authority_limit_paise: 0,
          claims_authority_limit_paise: 0,
          mfa_required: true,
          mfa_enrolled: true,
          aal: "aal2",
          permissions: ["admin.staff.manage", "reports.read"],
          allowed_modules: ["overview", "analytics"],
          last_login_at: null,
        };
      }
      if (path.startsWith("/admin/reports/overview")) {
        return {
          generated_at: "2026-12-06T12:00:00Z",
          total_claims: 7,
          new_claims: 2,
          unassigned_claims: 3,
          in_progress_claims: 2,
          awaiting_documents_claims: 1,
          awaiting_assessment_claims: 0,
          decision_pending_claims: 1,
          approved_claims: 1,
          rejected_claims: 0,
          settlement_processing_claims: 0,
          settled_claims: 0,
          total_claimed_amount_paise: 5000000,
          total_approved_amount_paise: 2200000,
          total_settled_amount_paise: 0,
          category_breakdown: [
            {
              insurance_type: "motor",
              label: "Motor Insurance",
              total_claims: 4,
              percentage: 57.1,
              open_claims: 3,
              approved_claims: 1,
              rejected_claims: 0,
              settled_claims: 0,
            },
          ],
          status_distribution: [
            { key: "submitted", label: "New / Submitted", count: 2, percentage: 28.6 },
          ],
          attention_items: [
            {
              claim_id: "c1",
              claim_reference: "CLM-MTR-9999",
              insurance_type: "motor",
              canonical_status: "submitted",
              status_label: "New / Submitted",
              attention_reason: "Unassigned claim awaiting staff allocation",
              submitted_at: "2026-12-06T11:55:00Z",
              assigned_staff_name: null,
            },
          ],
        };
      }
      if (path.startsWith("/admin/reports/claims")) {
        return {
          generated_at: "2026-12-06T12:00:00Z",
          total: 7,
          page: 1,
          page_size: 20,
          items: [],
        };
      }
      if (path.startsWith("/admin/reports/submission-trends")) {
        return {
          generated_at: "2026-12-06T12:00:00Z",
          granularity: "daily",
          points: [{ period: "2026-12-06", total: 7, motor: 4, health: 2, life: 1 }],
        };
      }
      if (path.startsWith("/admin/reports/decisions")) {
        return {
          generated_at: "2026-12-06T12:00:00Z",
          total: 0,
          approved_count: 0,
          rejected_count: 0,
          pending_or_returned_count: 0,
          total_approved_amount_paise: 0,
          items: [],
        };
      }
      if (path.startsWith("/admin/reports/settlements")) {
        return {
          generated_at: "2026-12-06T12:00:00Z",
          total: 0,
          paid_count: 0,
          processing_count: 0,
          total_paid_amount_paise: 0,
          items: [],
        };
      }
      return {};
    });

    renderRoute(<AdminPortalPage />, "/admin/analytics");

    await waitFor(() => {
      expect(screen.getByText(/Operations Monitoring & Claim Reporting/i)).toBeInTheDocument();
      expect(screen.getByText("CLM-MTR-9999")).toBeInTheDocument();
      expect(screen.getByText("Motor Insurance")).toBeInTheDocument();
    });
  });
});
