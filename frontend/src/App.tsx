import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { AuthCallbackPage } from "@/pages/AuthCallbackPage";
import { ClaimDetailPage } from "@/pages/ClaimDetailPage";
import { ClaimsPage } from "@/pages/ClaimsPage";
import { ClaimWizardPage } from "@/pages/ClaimWizardPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DocumentsPage } from "@/pages/DocumentsPage";
import { EducationPage } from "@/pages/EducationPage";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { GaragesPage } from "@/pages/GaragesPage";
import { GrievancesPage } from "@/pages/GrievancesPage";
import { LoginPage } from "@/pages/LoginPage";
import { MfaChallengePage } from "@/pages/MfaChallengePage";
import { NotificationsPage } from "@/pages/NotificationsPage";
import { OnboardingPage } from "@/pages/OnboardingPage";
import { PaymentDetailPage } from "@/pages/PaymentDetailPage";
import { PaymentsPage } from "@/pages/PaymentsPage";
import { PoliciesPage } from "@/pages/PoliciesPage";
import { PolicyDetailPage } from "@/pages/PolicyDetailPage";
import { PolicyLinksPage } from "@/pages/PolicyLinksPage";
import { PreferencesPage } from "@/pages/PreferencesPage";
import { PrivacyPage } from "@/pages/PrivacyPage";
import { ProfilePage } from "@/pages/ProfilePage";
import { QuoteComparePage } from "@/pages/QuoteComparePage";
import { RegisterPage } from "@/pages/RegisterPage";
import { RepairsPage } from "@/pages/RepairsPage";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";
import { RoadsidePage } from "@/pages/RoadsidePage";
import { SecuritySettingsPage } from "@/pages/SecuritySettingsPage";
import { SupportPage } from "@/pages/SupportPage";
import { VehicleDetailPage } from "@/pages/VehicleDetailPage";
import { VehiclesPage } from "@/pages/VehiclesPage";
import { VerifyEmailPage } from "@/pages/VerifyEmailPage";
import { VerifyPhonePage } from "@/pages/VerifyPhonePage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000,
    },
  },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { session, isLoading, aalRequired } = useAuth();
  if (isLoading) {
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
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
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
          <ProtectedRoute>
            <PoliciesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/policies/quotes"
        element={
          <ProtectedRoute>
            <QuoteComparePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/policies/:policyId"
        element={
          <ProtectedRoute>
            <PolicyDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/claims"
        element={
          <ProtectedRoute>
            <ClaimsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/claims/new"
        element={
          <ProtectedRoute>
            <ClaimWizardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/claims/:claimId"
        element={
          <ProtectedRoute>
            <ClaimDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/documents"
        element={
          <ProtectedRoute>
            <DocumentsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/payments"
        element={
          <ProtectedRoute>
            <PaymentsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/payments/:paymentId"
        element={
          <ProtectedRoute>
            <PaymentDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/repairs"
        element={
          <ProtectedRoute>
            <RepairsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/garages"
        element={
          <ProtectedRoute>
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
        path="/dashboard"
        element={
          <ProtectedRoute>
            <DashboardPage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </MotionConfig>
  );
}
