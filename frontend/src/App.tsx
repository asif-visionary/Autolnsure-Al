import React, { lazy, Suspense } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { getRoleDashboardPath, normalizeRole, type AppRole } from "@/lib/roles";
import { LoginPage } from "@/pages/LoginPage";

function lazyNamed<T extends Record<string, React.ComponentType<any>>>(
  loader: () => Promise<T>,
  name: keyof T
) {
  return lazy(() => loader().then((m) => ({ default: m[name] })));
}

const AuthCallbackPage = lazyNamed(() => import("@/pages/AuthCallbackPage"), "AuthCallbackPage");
const ClaimDetailPage = lazyNamed(() => import("@/pages/ClaimDetailPage"), "ClaimDetailPage");
const ClaimsPage = lazyNamed(() => import("@/pages/ClaimsPage"), "ClaimsPage");
const ClaimWizardPage = lazyNamed(() => import("@/pages/ClaimWizardPage"), "ClaimWizardPage");
const DashboardPage = lazyNamed(() => import("@/pages/DashboardPage"), "DashboardPage");
const DocumentsPage = lazyNamed(() => import("@/pages/DocumentsPage"), "DocumentsPage");
const EducationPage = lazyNamed(() => import("@/pages/EducationPage"), "EducationPage");
const ForgotPasswordPage = lazyNamed(() => import("@/pages/ForgotPasswordPage"), "ForgotPasswordPage");
const GaragesPage = lazyNamed(() => import("@/pages/GaragesPage"), "GaragesPage");
const GrievancesPage = lazyNamed(() => import("@/pages/GrievancesPage"), "GrievancesPage");
const MfaChallengePage = lazyNamed(() => import("@/pages/MfaChallengePage"), "MfaChallengePage");
const NotificationsPage = lazyNamed(() => import("@/pages/NotificationsPage"), "NotificationsPage");
const OnboardingPage = lazyNamed(() => import("@/pages/OnboardingPage"), "OnboardingPage");
const PaymentDetailPage = lazyNamed(() => import("@/pages/PaymentDetailPage"), "PaymentDetailPage");
const PaymentsPage = lazyNamed(() => import("@/pages/PaymentsPage"), "PaymentsPage");
const PoliciesPage = lazyNamed(() => import("@/pages/PoliciesPage"), "PoliciesPage");
const PolicyDetailPage = lazyNamed(() => import("@/pages/PolicyDetailPage"), "PolicyDetailPage");
const PolicyLinksPage = lazyNamed(() => import("@/pages/PolicyLinksPage"), "PolicyLinksPage");
const PreferencesPage = lazyNamed(() => import("@/pages/PreferencesPage"), "PreferencesPage");
const PrivacyPage = lazyNamed(() => import("@/pages/PrivacyPage"), "PrivacyPage");
const ProfilePage = lazyNamed(() => import("@/pages/ProfilePage"), "ProfilePage");
const QuoteComparePage = lazyNamed(() => import("@/pages/QuoteComparePage"), "QuoteComparePage");
const RegisterPage = lazyNamed(() => import("@/pages/RegisterPage"), "RegisterPage");
const RepairsPage = lazyNamed(() => import("@/pages/RepairsPage"), "RepairsPage");
const ResetPasswordPage = lazyNamed(() => import("@/pages/ResetPasswordPage"), "ResetPasswordPage");
const RoadsidePage = lazyNamed(() => import("@/pages/RoadsidePage"), "RoadsidePage");
const SecuritySettingsPage = lazyNamed(() => import("@/pages/SecuritySettingsPage"), "SecuritySettingsPage");
const SupportPage = lazyNamed(() => import("@/pages/SupportPage"), "SupportPage");
const VehicleDetailPage = lazyNamed(() => import("@/pages/VehicleDetailPage"), "VehicleDetailPage");
const VehiclesPage = lazyNamed(() => import("@/pages/VehiclesPage"), "VehiclesPage");
const VerifyEmailPage = lazyNamed(() => import("@/pages/VerifyEmailPage"), "VerifyEmailPage");
const VerifyPhonePage = lazyNamed(() => import("@/pages/VerifyPhonePage"), "VerifyPhonePage");
const PublicKnowledgeHubPage = lazyNamed(
  () => import("@/pages/PublicKnowledgeHubPage"),
  "PublicKnowledgeHubPage"
);
const PublicHomePage = lazyNamed(() => import("@/pages/PublicHomePage"), "PublicHomePage");
const EnterprisePage = lazyNamed(() => import("@/pages/EnterprisePage"), "EnterprisePage");
const WhyAutoInsurePage = lazyNamed(() => import("@/pages/WhyAutoInsurePage"), "WhyAutoInsurePage");
const PublicSupportPage = lazyNamed(() => import("@/pages/PublicSupportPage"), "PublicSupportPage");
const AdminLoginPage = lazyNamed(() => import("@/pages/AdminLoginPage"), "AdminLoginPage");
const AdminPortalPage = lazyNamed(() => import("@/pages/AdminPortalPage"), "AdminPortalPage");
const StaffDashboardPage = lazyNamed(() => import("@/pages/StaffDashboardPage"), "StaffDashboardPage");
const StaffLoginPage = lazyNamed(() => import("@/pages/StaffLoginPage"), "StaffLoginPage");
const StaffPortalPage = lazyNamed(() => import("@/pages/StaffPortalPage"), "StaffPortalPage");
const SuperAdminPortalPage = lazyNamed(() => import("@/pages/SuperAdminPortalPage"), "SuperAdminPortalPage");
const InsuranceGuidePage = lazyNamed(
  () => import("@/pages/InsuranceGuidePage"),
  "InsuranceGuidePage"
);
const HealthInsuranceLandingPage = lazyNamed(
  () => import("@/pages/HealthInsuranceLandingPage"),
  "HealthInsuranceLandingPage"
);
const HealthDashboardPage = lazyNamed(
  () => import("@/pages/HealthDashboardPage"),
  "HealthDashboardPage"
);
const LifeInsuranceLandingPage = lazyNamed(
  () => import("@/pages/LifeInsuranceLandingPage"),
  "LifeInsuranceLandingPage"
);
const LifeDashboardPage = lazyNamed(
  () => import("@/pages/LifeDashboardPage"),
  "LifeDashboardPage"
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000,
    },
  },
});

function ProtectedRoute({
  children,
  allowedRoles,
}: {
  children: React.ReactNode;
  allowedRoles?: AppRole[];
}) {
  const { session, authContext, isLoading, aalRequired, syncError, refreshAuth, signOut } =
    useAuth();
  if (session && !authContext && syncError) {
    return (
      <main
        role="alert"
        className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background p-6 text-center text-foreground"
      >
        <h1 className="text-xl font-bold">Profile Synchronization Needed</h1>
        <p className="max-w-md text-sm text-muted-foreground">{syncError}</p>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => void refreshAuth()}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
          >
            Retry Profile Sync
          </button>
          <button
            type="button"
            onClick={() => void signOut()}
            className="rounded-md border px-4 py-2 text-sm font-medium"
          >
            Sign Out
          </button>
        </div>
      </main>
    );
  }
  if (isLoading || (session && !authContext)) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">
        Loading your secure session...
      </div>
    );
  }
  if (!session) {
    return <Navigate to="/login" replace />;
  }
  if (aalRequired) {
    return <Navigate to="/mfa/challenge" replace />;
  }
  if (allowedRoles && authContext) {
    const currentRole = normalizeRole(authContext.role);
    if (!allowedRoles.includes(currentRole)) {
      return (
        <main
          role="alert"
          className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background p-6 text-center text-foreground"
        >
          <h1 className="text-2xl font-bold">403 — Access Denied</h1>
          <p className="max-w-md text-sm text-muted-foreground">
            Your account role does not have permission to access this workspace.
          </p>
          <Link
            to={getRoleDashboardPath(currentRole)}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
          >
            Return to Your Dashboard
          </Link>
        </main>
      );
    }
  }
  return <>{children}</>;
}

function RouteFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center text-sm text-muted-foreground">
      Loading page...
    </div>
  );
}

export function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route path="/" element={<PublicHomePage />} />
        <Route path="/enterprise" element={<EnterprisePage />} />
        <Route path="/health" element={<HealthInsuranceLandingPage />} />
        <Route path="/insurance/health" element={<HealthInsuranceLandingPage />} />
        <Route path="/life" element={<LifeInsuranceLandingPage />} />
        <Route path="/insurance/life" element={<LifeInsuranceLandingPage />} />
        <Route path="/why-autoinsure" element={<WhyAutoInsurePage />} />
        <Route path="/support-center" element={<PublicSupportPage />} />
        <Route path="/knowledge-hub" element={<PublicKnowledgeHubPage topic="hub" />} />
        <Route path="/insurance/car" element={<InsuranceGuidePage vehicleKind="car" topic="hub" />} />
        <Route
          path="/insurance/car/third-party"
          element={<InsuranceGuidePage vehicleKind="car" topic="third-party" />}
        />
        <Route
          path="/insurance/car/comprehensive"
          element={<InsuranceGuidePage vehicleKind="car" topic="comprehensive" />}
        />
        <Route
          path="/insurance/car/own-damage"
          element={<InsuranceGuidePage vehicleKind="car" topic="own-damage" />}
        />
        <Route
          path="/insurance/car/zero-depreciation"
          element={<InsuranceGuidePage vehicleKind="car" topic="zero-depreciation" />}
        />
        <Route path="/insurance/bike" element={<InsuranceGuidePage vehicleKind="bike" topic="hub" />} />
        <Route
          path="/insurance/bike/third-party"
          element={<InsuranceGuidePage vehicleKind="bike" topic="third-party" />}
        />
        <Route
          path="/insurance/bike/comprehensive"
          element={<InsuranceGuidePage vehicleKind="bike" topic="comprehensive" />}
        />
        <Route
          path="/insurance/bike/own-damage"
          element={<InsuranceGuidePage vehicleKind="bike" topic="own-damage" />}
        />
        <Route
          path="/insurance/bike/zero-depreciation"
          element={<InsuranceGuidePage vehicleKind="bike" topic="zero-depreciation" />}
        />
        <Route path="/car-insurance" element={<PublicKnowledgeHubPage topic="car" />} />
        <Route path="/bike-insurance" element={<PublicKnowledgeHubPage topic="bike" />} />
        <Route path="/glossary" element={<PublicKnowledgeHubPage topic="glossary" />} />
        <Route path="/policy-comparison" element={<PublicKnowledgeHubPage topic="comparison" />} />
        <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/auth/callback" element={<AuthCallbackPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/mfa/challenge" element={<MfaChallengePage />} />

      <Route
        path="/verify-phone"
        element={
          <ProtectedRoute>
            <VerifyPhonePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/onboarding"
        element={
          <ProtectedRoute>
            <OnboardingPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/policy-links"
        element={
          <ProtectedRoute>
            <PolicyLinksPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/settings/security"
        element={
          <ProtectedRoute>
            <SecuritySettingsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/profile"
        element={
          <ProtectedRoute>
            <ProfilePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/vehicles"
        element={
          <ProtectedRoute>
            <VehiclesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/vehicles/:vehicleId"
        element={
          <ProtectedRoute>
            <VehicleDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/policies"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <PoliciesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/policies/quotes"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <QuoteComparePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/policies/:policyId"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <PolicyDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/claims"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <ClaimsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/claims/new"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <ClaimWizardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/claims/:claimId"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <ClaimDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/documents"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <DocumentsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/payments"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <PaymentsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/payments/:paymentId"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <PaymentDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/repairs"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <RepairsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/garages"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <GaragesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/roadside"
        element={
          <ProtectedRoute>
            <RoadsidePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/support"
        element={
          <ProtectedRoute>
            <SupportPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/notifications"
        element={
          <ProtectedRoute>
            <NotificationsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/grievances"
        element={
          <ProtectedRoute>
            <GrievancesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/education"
        element={
          <ProtectedRoute>
            <EducationPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/preferences"
        element={
          <ProtectedRoute>
            <PreferencesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/privacy"
        element={
          <ProtectedRoute>
            <PrivacyPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/customer/dashboard"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <DashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/health/dashboard"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <HealthDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/life/dashboard"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <LifeDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute allowedRoles={["customer"]}>
            <DashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/claims/dashboard"
        element={
          <ProtectedRoute allowedRoles={["claims_officer"]}>
            <StaffDashboardPage role="claims_officer" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/fraud/dashboard"
        element={
          <ProtectedRoute allowedRoles={["fraud_investigator"]}>
            <StaffDashboardPage role="fraud_investigator" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/finance/dashboard"
        element={
          <ProtectedRoute allowedRoles={["finance_manager"]}>
            <StaffDashboardPage role="finance_manager" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/dashboard"
        element={
          <ProtectedRoute allowedRoles={["admin"]}>
            <StaffDashboardPage role="admin" />
          </ProtectedRoute>
        }
      />
      <Route path="/admin/login" element={<AdminLoginPage mode="admin" />} />
      <Route path="/super-admin/login" element={<AdminLoginPage mode="super_admin" />} />
      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRoles={["admin", "super_admin"]}>
            <AdminPortalPage defaultSection="overview" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/admin/:section"
        element={
          <ProtectedRoute allowedRoles={["admin", "super_admin"]}>
            <AdminPortalPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/super-admin"
        element={
          <ProtectedRoute allowedRoles={["super_admin"]}>
            <SuperAdminPortalPage defaultSection="dashboard" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/super-admin/:section"
        element={
          <ProtectedRoute allowedRoles={["super_admin"]}>
            <SuperAdminPortalPage />
          </ProtectedRoute>
        }
      />
      <Route path="/staff/login" element={<StaffLoginPage />} />
      <Route
        path="/staff"
        element={
          <ProtectedRoute
            allowedRoles={[
              "claims_officer",
              "underwriter",
              "document_verifier",
              "fraud_investigator",
              "customer_support",
              "finance_manager",
              "operations_supervisor",
              "admin",
              "super_admin",
            ]}
          >
            <StaffPortalPage defaultSection="overview" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/assigned"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-assigned" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/new"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-new" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/in-review"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-in-review" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/pending-information"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-pending-info" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/completed"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-completed" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/documents/verification"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="documents-verification" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/ai-assessment"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-ai-assessment" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/amount-prediction"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-amount-prediction" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/damage-assessment"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-damage-assessment" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/estimation-explanation"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-estimation-explanation" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/decision-queue"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-decision-queue" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/history"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claims-history" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/claims/:claimId"
        element={
          <ProtectedRoute allowedRoles={["claims_officer", "underwriter", "document_verifier", "fraud_investigator", "customer_support", "finance_manager", "operations_supervisor", "admin", "super_admin"]}>
            <StaffPortalPage defaultSection="claim-detail" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/staff/:section"
        element={
          <ProtectedRoute
            allowedRoles={[
              "claims_officer",
              "underwriter",
              "document_verifier",
              "fraud_investigator",
              "customer_support",
              "finance_manager",
              "operations_supervisor",
              "admin",
              "super_admin",
            ]}
          >
            <StaffPortalPage />
          </ProtectedRoute>
        }
      />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <ErrorBoundary>
            <AppRoutes />
          </ErrorBoundary>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
