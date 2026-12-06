import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, Lock, ShieldAlert, ShieldCheck } from "lucide-react";
import { z } from "zod";
import { AuthLayout } from "@/components/AuthLayout";
import {
  TurnstileWidget,
  type TurnstileWidgetHandle,
} from "@/components/security/TurnstileWidget";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { mapSupabaseSignInError } from "@/lib/authErrors";
import { isSupabaseConfigured } from "@/lib/env";
import { normalizeRole } from "@/lib/roles";
import { getSupabaseClient } from "@/lib/supabase";
import { loginSchema } from "@/lib/validators";
import { isTurnstileEnabled } from "@/services/security/turnstileService";
import type { StaffProfileData } from "@/types/staff";

type AdminLoginForm = z.infer<typeof loginSchema>;

export function AdminLoginPage({ mode = "admin" }: { mode?: "admin" | "super_admin" }) {
  const isSuperAdmin = mode === "super_admin";
  const navigate = useNavigate();
  const { syncBackendSession, signOut } = useAuth();
  const supabase = getSupabaseClient();
  const configured = isSupabaseConfigured();
  const turnstileRequired = isTurnstileEnabled();
  const turnstileRef = useRef<TurnstileWidgetHandle | null>(null);

  const [showPassword, setShowPassword] = useState(false);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AdminLoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (values: AdminLoginForm) => {
    if (!configured) {
      setErrorMessage("Authentication service is not configured in this environment.");
      return;
    }
    if (turnstileRequired && !captchaToken) {
      setErrorMessage("Please complete the security verification before signing in.");
      return;
    }
    setErrorMessage(null);

    const { data, error } = await supabase.auth.signInWithPassword({
      email: values.email,
      password: values.password,
      options: captchaToken ? { captchaToken } : undefined,
    });
    turnstileRef.current?.reset();

    if (error) {
      setErrorMessage(
        mapSupabaseSignInError(error, "Invalid administrator credentials or unverified account.")
      );
      return;
    }

    const { data: aalData } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
    if (aalData && aalData.nextLevel === "aal2" && aalData.currentLevel !== "aal2") {
      navigate("/mfa/challenge");
      return;
    }

    const token = data.session?.access_token;
    const ctx = await syncBackendSession(token, { provider: "email" });
    if (!ctx) {
      setErrorMessage("Signed in, but failed to synchronize administrator session.");
      return;
    }

    const role = normalizeRole(ctx.role);
    if (isSuperAdmin && role !== "super_admin") {
      await signOut();
      setErrorMessage("Super Admin Portal access requires an authorized Super Administrator account.");
      return;
    }
    if (!isSuperAdmin && role !== "admin" && role !== "super_admin") {
      await signOut();
      setErrorMessage("Admin Portal access requires an authorized Administrator account.");
      return;
    }

    try {
      const staffProfile = await apiRequest<StaffProfileData>("/staff/profile", {}, token);
      if (staffProfile.employment_status !== "active" || staffProfile.account_status !== "active") {
        await signOut();
        setErrorMessage("This administrator account is suspended or inactive.");
        return;
      }
      navigate(isSuperAdmin ? "/super-admin/dashboard" : "/admin/overview", { replace: true });
    } catch (err) {
      await signOut();
      setErrorMessage(
        err instanceof ApiClientError ? err.message : "Unable to verify administrator privileges."
      );
    }
  };

  return (
    <AuthLayout
      title={isSuperAdmin ? "Super Admin Governance" : "Admin Control Centre"}
      subtitle={
        isSuperAdmin
          ? "Privileged platform security, global configuration, and maker-checker governance"
          : "Multi-insurance platform operations, RBAC, product governance, and oversight"
      }
    >
      <Card className={isSuperAdmin ? "border-destructive/40" : undefined}>
        <CardContent className="space-y-4 pt-6">
          <div className="flex items-center justify-between rounded-md border bg-muted/40 px-3 py-2 text-xs">
            <span className="flex items-center gap-1.5 font-medium">
              {isSuperAdmin ? (
                <ShieldAlert className="h-4 w-4 text-destructive" aria-hidden="true" />
              ) : (
                <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
              )}
              {isSuperAdmin ? "MFA & Privileged Audit Enforced" : "Server-Side RBAC & Audit Enforced"}
            </span>
            <Badge variant={isSuperAdmin ? "destructive" : "outline"}>
              {isSuperAdmin ? "Super Admin" : "Admin"}
            </Badge>
          </div>

          {errorMessage && (
            <Alert variant="destructive">
              <AlertTitle>Access Denied</AlertTitle>
              <AlertDescription>{errorMessage}</AlertDescription>
            </Alert>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="admin-email">Administrator Email</Label>
              <Input
                id="admin-email"
                type="email"
                autoComplete="email"
                placeholder={isSuperAdmin ? "superadmin@autoinsure.in" : "admin@autoinsure.in"}
                {...register("email")}
              />
              {errors.email && <p className="text-xs text-destructive">{errors.email.message}</p>}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="admin-password">Password</Label>
                <Link to="/forgot-password" className="text-xs text-primary hover:underline">
                  Reset password
                </Link>
              </div>
              <div className="relative">
                <Input
                  id="admin-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  className="absolute right-2.5 top-2.5 text-muted-foreground hover:text-foreground"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && (
                <p className="text-xs text-destructive">{errors.password.message}</p>
              )}
            </div>

            {turnstileRequired && (
              <TurnstileWidget
                action="login"
                ref={turnstileRef}
                onTokenChange={setCaptchaToken}
              />
            )}

            <Button
              type="submit"
              variant={isSuperAdmin ? "destructive" : "default"}
              className="w-full"
              disabled={isSubmitting}
            >
              <Lock className="mr-2 h-4 w-4" aria-hidden="true" />
              {isSubmitting
                ? "Verifying Privileges..."
                : isSuperAdmin
                  ? "Sign In to Super Admin Portal"
                  : "Sign In to Admin Portal"}
            </Button>
          </form>

          <p className="rounded-md bg-muted/50 p-3 text-xs text-muted-foreground">
            Public registration is disabled. Administrator accounts are provisioned via authorized
            invitation and MFA controls.{" "}
            <Link to="/staff/login" className="font-medium text-primary hover:underline">
              Staff Portal
            </Link>{" "}
            •{" "}
            <Link to="/login" className="font-medium text-primary hover:underline">
              Customer Login
            </Link>
          </p>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
