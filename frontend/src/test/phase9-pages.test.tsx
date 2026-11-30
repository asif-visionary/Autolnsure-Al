import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { NotificationsPage } from "@/pages/NotificationsPage";
import { GrievancesPage } from "@/pages/GrievancesPage";
import { EducationPage } from "@/pages/EducationPage";
import { PreferencesPage } from "@/pages/PreferencesPage";
import { PrivacyPage } from "@/pages/PrivacyPage";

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
  apiRequest: vi.fn(async (path: string) => {
    if (path.startsWith("/customer/notifications/preferences")) {
      return {
        in_app_enabled: true,
        email_enabled: false,
        sms_enabled: false,
        whatsapp_enabled: false,
        claims_updates: true,
        payment_reminders: true,
        renewal_reminders: true,
        document_alerts: true,
        repair_roadside_alerts: true,
        grievance_updates: true,
        security_alerts: true,
        marketing_updates: false,
        quiet_hours_start: null,
        quiet_hours_end: null,
        timezone: "Asia/Kolkata",
        updated_at: "2026-11-30T10:00:00Z",
        channel_availability: [
          { channel: "in_app", configured: true, status: "available", reason: "Active" },
          { channel: "email", configured: false, status: "unavailable", reason: "Not configured" },
        ],
      };
    }
    if (path.startsWith("/customer/notifications")) {
      return {
        items: [
          {
            id: "n-1",
            channel: "in_app",
            event_type: "claim_submitted",
            title: "Claim registered",
            body: "Your claim was filed.",
            action_url: "/claims",
            delivery_status: "delivered",
            read_at: null,
            created_at: "2026-11-30T10:00:00Z",
            why_received_reason: "Triggered by claim submission.",
            source_reference_type: "claim",
            source_reference_id: "c-1",
          },
        ],
        unread_count: 1,
        total_count: 1,
        channel_availability: [
          { channel: "in_app", configured: true, status: "available", reason: "Active" },
          { channel: "email", configured: false, status: "unavailable", reason: "Not configured" },
        ],
      };
    }
    if (path.startsWith("/customer/grievances")) {
      return {
        items: [],
        total_count: 0,
        regulator_guidance: {
          platform_sla_note: "15-day resolution SLA.",
          bima_bharosa_portal: "https://bimabharosa.irdai.gov.in",
          bima_bharosa_note: "IRDAI portal",
          ombudsman_portal: "https://www.cioins.co.in",
          ombudsman_note: "Ombudsman portal",
        },
      };
    }
    if (path.startsWith("/education/glossary")) {
      return [
        {
          slug: "idv",
          term: "IDV (Insured Declared Value)",
          term_ta: "IDV",
          category: "coverage",
          plain_english_summary: "Maximum sum insured.",
          plain_tamil_summary: "அதிகபட்ச தொகை.",
          example: "Example IDV",
          source_note: "IRDAI",
        },
      ];
    }
    if (path.startsWith("/education/accident-guidance")) {
      return [
        {
          step_number: 1,
          title: "Ensure Personal Safety",
          title_ta: "பாதுகாப்பு",
          checklist: ["Move to safety"],
          checklist_ta: ["பாதுகாப்பான இடம்"],
          safety_note: "Safety first.",
        },
      ];
    }
    if (path.startsWith("/customer/policies")) {
      return { items: [] };
    }
    if (path.startsWith("/customer/settings")) {
      return {
        preferred_language: "en",
        text_size: "standard",
        high_contrast: false,
        reduced_motion: false,
        screen_reader_hints: false,
        date_format: "DD/MM/YYYY",
        currency_display: "INR",
        updated_at: "2026-11-30T10:00:00Z",
      };
    }
    if (path.startsWith("/customer/privacy/overview")) {
      return {
        privacy_policy_version: "2026-11",
        terms_of_service_version: "2026-11",
        data_categories_collected: [
          {
            category: "Identity & Profile",
            purpose: "KYC matching",
            retention: "Statutory retention",
          },
        ],
        consents: [],
        active_deletion_request: null,
        recent_privacy_requests: [],
      };
    }
    return {};
  }),
}));

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Phase 9 Customer Pages", () => {
  it("renders NotificationsPage with inbox and honest channel availability", async () => {
    renderWithProviders(<NotificationsPage />);
    expect(await screen.findByText("Claim registered")).toBeTruthy();
    expect(screen.getByText("Unavailable")).toBeTruthy();
  });

  it("renders GrievancesPage with registration form and regulator guidance", async () => {
    renderWithProviders(<GrievancesPage />);
    expect(await screen.findByText("Register a Grievance")).toBeTruthy();
    expect(await screen.findByText("https://bimabharosa.irdai.gov.in")).toBeTruthy();
  });

  it("renders EducationPage with glossary and accident safety checklist", async () => {
    renderWithProviders(<EducationPage />);
    expect(await screen.findByText("IDV (Insured Declared Value)")).toBeTruthy();
    expect(await screen.findByText("Ensure Personal Safety")).toBeTruthy();
  });

  it("renders PreferencesPage with language and accessibility controls", async () => {
    renderWithProviders(<PreferencesPage />);
    expect(await screen.findByText("High Contrast Mode")).toBeTruthy();
  });

  it("renders PrivacyPage with privacy notice and account deletion confirmation", async () => {
    renderWithProviders(<PrivacyPage />);
    expect(await screen.findByText("Identity & Profile")).toBeTruthy();
    expect(screen.getByText("Submit Account Deletion Request")).toBeTruthy();
  });
});
