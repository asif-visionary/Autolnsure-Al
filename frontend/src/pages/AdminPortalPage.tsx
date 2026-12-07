import { useState } from "react";
import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Lock } from "lucide-react";
import { AdminExceptionsWorkspace } from "@/components/admin/AdminExceptionsWorkspace";
import { AdminLayout } from "@/components/admin/AdminLayout";
import { AdminNotificationDeliveryWorkspace } from "@/components/admin/AdminNotificationDeliveryWorkspace";
import { AdminPerformanceWorkspace } from "@/components/admin/AdminPerformanceWorkspace";
import { AdminReportsWorkspace } from "@/components/admin/AdminReportsWorkspace";
import { AdminWorkforceWorkspace } from "@/components/admin/AdminWorkforceWorkspace";
import {
  AdminAIOperationsWorkspace,
  AdminAssignmentsWorkspace,
  AdminCustomersWorkspace,
  AdminDepartmentsWorkspace,
  AdminOverviewWorkspace,
  AdminProductsWorkspace,
  AdminRolesMatrixWorkspace,
  AdminSettingsWorkspace,
} from "@/components/admin/AdminWorkspaces";
import { StaffClaimsSection } from "@/components/staff/StaffClaimsSection";
import {
  StaffAdminSection,
  StaffApplicationsSection,
  StaffDocumentsSection,
  StaffFinanceSection,
  StaffNotificationsSection,
} from "@/components/staff/StaffSecondaryWorkspaces";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import type { StaffProfileData } from "@/types/staff";

const TITLES: Record<string, string> = {
  overview: "Admin Overview",
  customers: "Customer Management",
  staff: "Staff Management",
  workload: "Workload & Capacity Management",
  roles: "Roles and Permissions",
  departments: "Departments & Designations",
  products: "Insurance Products",
  policies: "Policy Oversight",
  applications: "Application Oversight",
  claims: "Claims Overview",
  assignments: "Claim Assignment Management",
  exceptions: "Operational Exceptions & Escalation",
  ai: "AI & Agent Operations",
  performance: "SLA Monitoring & Performance",
  documents: "Document Management",
  finance: "Payments & Transactions",
  analytics: "Reports and Analytics",
  notifications: "Notifications",
  audit: "Audit Logs",
  settings: "System Settings",
};

export function AdminPortalPage({ defaultSection = "overview" }: { defaultSection?: string }) {
  const { section } = useParams<{ section?: string }>();
  const activeSection = section && TITLES[section] ? section : defaultSection;
  const { session } = useAuth();
  const [globalSearch, setGlobalSearch] = useState("");

  const profileQuery = useQuery({
    queryKey: ["staff-profile"],
    queryFn: () => apiRequest<StaffProfileData>("/staff/profile"),
    enabled: Boolean(session),
  });

  const profile = profileQuery.data ?? null;

  const renderContent = () => {
    if (profileQuery.isLoading) {
      return <p className="py-12 text-center text-sm text-muted-foreground">Loading Admin Control Centre...</p>;
    }
    if (profileQuery.isError) {
      return (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Profile Sync Error</AlertTitle>
          <AlertDescription>Unable to verify administrator profile.</AlertDescription>
        </Alert>
      );
    }
    if (profile && profile.role !== "admin" && profile.role !== "super_admin") {
      return (
        <Alert variant="destructive">
          <Lock className="h-4 w-4" />
          <AlertTitle>403 — Administrator Access Required</AlertTitle>
          <AlertDescription>Your account does not hold Administrator privileges.</AlertDescription>
        </Alert>
      );
    }

    switch (activeSection) {
      case "customers":
        return <AdminCustomersWorkspace globalSearch={globalSearch} />;
      case "staff":
        return <AdminWorkforceWorkspace globalSearch={globalSearch} defaultTab="directory" />;
      case "workload":
        return <AdminWorkforceWorkspace globalSearch={globalSearch} defaultTab="workload" />;
      case "audit":
        return <StaffAdminSection />;
      case "roles":
        return <AdminRolesMatrixWorkspace />;
      case "departments":
        return <AdminDepartmentsWorkspace />;
      case "products":
        return <AdminProductsWorkspace />;
      case "policies":
      case "applications":
        return <StaffApplicationsSection canUnderwrite={false} />;
      case "claims":
        return <StaffClaimsSection globalSearch={globalSearch} canDecide={false} />;
      case "assignments":
        return <AdminAssignmentsWorkspace />;
      case "exceptions":
        return <AdminExceptionsWorkspace globalSearch={globalSearch} />;
      case "ai":
        return <AdminAIOperationsWorkspace />;
      case "documents":
        return <StaffDocumentsSection canVerify={false} />;
      case "finance":
        return <StaffFinanceSection canApproveRefunds={true} />;
      case "analytics":
        return <AdminReportsWorkspace globalSearch={globalSearch} />;
      case "performance":
        return <AdminPerformanceWorkspace globalSearch={globalSearch} />;
      case "notifications":
        return (
          <div className="space-y-6">
            <AdminNotificationDeliveryWorkspace />
            <StaffNotificationsSection />
          </div>
        );
      case "settings":
        return <AdminSettingsWorkspace />;
      case "overview":
      default:
        return <AdminOverviewWorkspace />;
    }
  };

  return (
    <AdminLayout
      mode="admin"
      title={TITLES[activeSection] ?? "Admin Portal"}
      profile={profile}
      globalSearch={globalSearch}
      onGlobalSearchChange={setGlobalSearch}
    >
      {renderContent()}
    </AdminLayout>
  );
}
