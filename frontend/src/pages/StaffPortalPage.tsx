import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Lock } from "lucide-react";
import { StaffClaimsSection } from "@/components/staff/StaffClaimsSection";
import { StaffCopilotSection } from "@/components/staff/StaffCopilotSection";
import { StaffLayout } from "@/components/staff/StaffLayout";
import { StaffOverviewSection } from "@/components/staff/StaffOverviewSection";
import {
  StaffAdminSection,
  StaffApplicationsSection,
  StaffCustomersSupportSection,
  StaffDocumentsSection,
  StaffFinanceSection,
  StaffFraudSection,
  StaffNotificationsSection,
  StaffProfileSection,
  StaffSupervisorReportsSection,
} from "@/components/staff/StaffSecondaryWorkspaces";
import { StaffTasksSection } from "@/components/staff/StaffTasksSection";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import type {
  StaffDashboardOverview,
  StaffNotificationItem,
  StaffProfileData,
} from "@/types/staff";

const SECTION_TITLES: Record<string, string> = {
  overview: "Staff Operations Overview",
  tasks: "My Tasks",
  applications: "Applications & Underwriting",
  claims: "Claims Management",
  documents: "Document Verification (PaddleOCR)",
  fraud: "Fraud & Risk Workspace",
  copilot: "InsureMate AI Staff Copilot",
  customers: "Customer Directory",
  support: "Support & Communications",
  finance: "Finance Operations",
  reports: "Supervisor & Operational Reports",
  admin: "Staff Provisioning & Audit",
  notifications: "Notifications",
  profile: "My Staff Profile",
};

const SECTION_PERMISSIONS: Record<string, string | undefined> = {
  overview: "staff.dashboard.view",
  tasks: "tasks.read.own",
  applications: "applications.read",
  claims: "claims.read",
  documents: "documents.read",
  fraud: "fraud.read",
  copilot: "copilot.use",
  customers: "customers.search",
  support: "support.read",
  finance: "finance.read",
  reports: "reports.read",
  admin: "admin.staff.manage",
};

export function StaffPortalPage({ defaultSection = "overview" }: { defaultSection?: string }) {
  const { section } = useParams<{ section?: string }>();
  const activeSection = section && SECTION_TITLES[section] ? section : defaultSection;
  const { session } = useAuth();
  const [globalSearch, setGlobalSearch] = useState("");

  const profileQuery = useQuery({
    queryKey: ["staff-profile"],
    queryFn: () => apiRequest<StaffProfileData>("/staff/profile"),
    enabled: Boolean(session),
  });

  const notificationsQuery = useQuery({
    queryKey: ["staff-notifications"],
    queryFn: () => apiRequest<StaffNotificationItem[]>("/staff/notifications"),
    enabled: Boolean(session),
  });

  const dashboardQuery = useQuery({
    queryKey: ["staff-dashboard"],
    queryFn: () => apiRequest<StaffDashboardOverview>("/staff/dashboard"),
    enabled: Boolean(session) && activeSection === "overview",
  });

  const profile = profileQuery.data ?? null;
  const permissions = new Set(profile?.permissions ?? []);
  const requiredPerm = SECTION_PERMISSIONS[activeSection];
  const hasAccess = !requiredPerm || permissions.has(requiredPerm);
  const unreadCount = (notificationsQuery.data ?? []).filter((n) => !n.is_read).length;

  const renderBody = () => {
    if (profileQuery.isLoading) {
      return (
        <div className="py-12 text-center text-sm text-muted-foreground" role="status">
          Verifying staff permissions and loading workspace...
        </div>
      );
    }

    if (profileQuery.isError) {
      return (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Staff Profile Unavailable</AlertTitle>
          <AlertDescription className="flex items-center justify-between gap-4">
            <span>Unable to load your server-authoritative staff profile.</span>
            <Button size="sm" variant="outline" onClick={() => void profileQuery.refetch()}>
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      );
    }

    if (!hasAccess) {
      return (
        <Alert variant="destructive">
          <Lock className="h-4 w-4" />
          <AlertTitle>Permission Denied</AlertTitle>
          <AlertDescription>
            Your role ({profile?.role_display_name}) does not hold the{" "}
            <code className="font-mono">{requiredPerm}</code> permission required for this
            workspace.
          </AlertDescription>
        </Alert>
      );
    }

    switch (activeSection) {
      case "tasks":
        return <StaffTasksSection globalSearch={globalSearch} />;
      case "claims":
        return (
          <StaffClaimsSection
            globalSearch={globalSearch}
            canDecide={permissions.has("claims.decide")}
          />
        );
      case "applications":
        return (
          <StaffApplicationsSection
            canUnderwrite={permissions.has("applications.underwrite")}
          />
        );
      case "documents":
        return <StaffDocumentsSection canVerify={permissions.has("documents.verify")} />;
      case "fraud":
        return <StaffFraudSection canInvestigate={permissions.has("fraud.investigate")} />;
      case "copilot":
        return <StaffCopilotSection />;
      case "customers":
        return <StaffCustomersSupportSection mode="customers" />;
      case "support":
        return <StaffCustomersSupportSection mode="support" />;
      case "finance":
        return (
          <StaffFinanceSection
            canApproveRefunds={permissions.has("finance.refund.approve")}
          />
        );
      case "reports":
        return <StaffSupervisorReportsSection />;
      case "admin":
        return <StaffAdminSection />;
      case "notifications":
        return <StaffNotificationsSection />;
      case "profile":
        return <StaffProfileSection profile={profile} />;
      case "overview":
      default:
        return (
          <StaffOverviewSection
            data={dashboardQuery.data}
            isLoading={dashboardQuery.isLoading}
            error={dashboardQuery.error}
            onRetry={() => void dashboardQuery.refetch()}
          />
        );
    }
  };

  return (
    <StaffLayout
      title={SECTION_TITLES[activeSection] ?? "Staff Portal"}
      staffProfile={profile}
      unreadNotificationsCount={unreadCount}
      globalSearch={globalSearch}
      onGlobalSearchChange={setGlobalSearch}
    >
      {renderBody()}
    </StaffLayout>
  );
}
