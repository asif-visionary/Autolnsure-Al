import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import { AdminLayout } from "@/components/admin/AdminLayout";
import { AdminRolesMatrixWorkspace } from "@/components/admin/AdminWorkspaces";
import {
  SuperAdminGlobalAuditWorkspace,
  SuperAdminSecurityWorkspace,
  SuperAdminSystemHealthWorkspace,
} from "@/components/super-admin/SuperAdminPlatformGovernance";
import {
  SuperAdminAdminsWorkspace,
  SuperAdminApprovalsWorkspace,
  SuperAdminConfigWorkspace,
  SuperAdminDashboardWorkspace,
} from "@/components/super-admin/SuperAdminWorkspaces";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import type { StaffProfileData } from "@/types/staff";

const TITLES: Record<string, string> = {
  dashboard: "Super Admin Global Dashboard",
  admins: "Administrator Account Governance",
  permissions: "Platform Permissions Matrix",
  approvals: "Maker-Checker Approval Requests",
  configuration: "Feature Flags & Global Config",
  security: "Security & Emergency Revocation",
  "system-health": "Platform System Health",
  audit: "Global Audit Records",
};

export function SuperAdminPortalPage({ defaultSection = "dashboard" }: { defaultSection?: string }) {
  const { section } = useParams<{ section?: string }>();
  const activeSection = section && TITLES[section] ? section : defaultSection;
  const { session } = useAuth();

  const profileQuery = useQuery({
    queryKey: ["staff-profile"],
    queryFn: () => apiRequest<StaffProfileData>("/staff/profile"),
    enabled: Boolean(session),
  });

  const profile = profileQuery.data ?? null;

  const renderContent = () => {
    if (profileQuery.isLoading) {
      return <p className="py-12 text-center text-sm text-muted-foreground">Verifying Super Admin Governance session...</p>;
    }
    if (profile && profile.role !== "super_admin") {
      return (
        <Alert variant="destructive">
          <Lock className="h-4 w-4" />
          <AlertTitle>403 — Super Admin Privilege Required</AlertTitle>
          <AlertDescription>
            This workspace is strictly restricted to Super Administrator accounts.
          </AlertDescription>
        </Alert>
      );
    }

    switch (activeSection) {
      case "admins":
        return <SuperAdminAdminsWorkspace />;
      case "security":
        return <SuperAdminSecurityWorkspace />;
      case "permissions":
        return <AdminRolesMatrixWorkspace />;
      case "approvals":
        return <SuperAdminApprovalsWorkspace />;
      case "configuration":
        return <SuperAdminConfigWorkspace />;
      case "audit":
        return <SuperAdminGlobalAuditWorkspace />;
      case "system-health":
        return <SuperAdminSystemHealthWorkspace />;
      case "dashboard":
      default:
        return <SuperAdminDashboardWorkspace />;
    }
  };

  return (
    <AdminLayout
      mode="super_admin"
      title={TITLES[activeSection] ?? "Super Admin Governance"}
      profile={profile}
    >
      {renderContent()}
    </AdminLayout>
  );
}
