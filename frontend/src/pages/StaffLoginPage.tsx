import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, Lock, ShieldCheck } from "lucide-react";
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
import { getRoleDashboardPath, isStaffRole } from "@/lib/roles";
import { getSupabaseClient } from "@/lib/supabase";
import { loginSchema } from "@/lib/validators";
import { isTurnstileEnabled } from "@/services/security/turnstileService";
import type { StaffProfileData } from "@/types/staff";

type StaffLoginForm = z.infer<typeof loginSchema>;

export function StaffLoginPage() {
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
  } = useForm<StaffLoginForm>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (values: StaffLoginForm) => {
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
        mapSupabaseSignInError(error, "Invalid employee credentials or account not verified.")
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
      setErrorMessage("Signed in, but failed to synchronize staff session.");
      return;
    }

    if (!isStaffRole(ctx.role)) {
      await signOut();
      setErrorMessage(
        "This portal is restricted to authorized AutoInsure AI staff. Customers should use the Customer Login."
      );
      return;
    }

    try {
      const staffProfile = await apiRequest<StaffProfileData>("/staff/profile", {}, token);
      if (staffProfile.employment_status !== "active" || staffProfile.account_status !== "active") {
        await signOut();
        setErrorMessage("Your staff employment or account status is not active. Contact your administrator.");
        return;
      }
      navigate(getRoleDashboardPath(staffProfile.role), { replace: true });
    } catch (err) {
      await signOut();
      if (err instanceof ApiClientError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Unable to verify your staff authorization profile.");
      }
    }
  };

  return (
    <AuthLayout
      title="Staff Operations Portal"
      subtitle="Authorized employee sign-in for Motor, Health, and Life Insurance operations"
    >
      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex items-center justify-between rounded-md border bg-muted/40 px-3 py-2 text-xs">
            <span className="flex items-center gap-1.5 font-medium">
              <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
              Enterprise RBAC &amp; Audit Enabled
            </span>
            <Badge variant="outline">Invite-Only</Badge>
          </div>

          {errorMessage && (
            <Alert variant="destructive">
              <AlertTitle>Sign-in blocked</AlertTitle>
              <AlertDescription>{errorMessage}</AlertDescription>
            </Alert>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="staff-email">Work Email</Label>
              <Input
                id="staff-email"
                type="email"
                autoComplete="email"
                placeholder="employee@autoinsure.in"
                {...register("email")}
              />
              {errors.email && <p className="text-xs text-destructive">{errors.email.message}</p>}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="staff-password">Password</Label>
                <Link to="/forgot-password" className="text-xs text-primary hover:underline">
                  Reset password
                </Link>
              </div>
              <div className="relative">
                <Input
                  id="staff-password"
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

            <Button type="submit" className="w-full" disabled={isSubmitting}>
              <Lock className="mr-2 h-4 w-4" aria-hidden="true" />
              {isSubmitting ? "Verifying Staff Access..." : "Sign In to Staff Portal"}
            </Button>
          </form>

          <p className="rounded-md bg-muted/50 p-3 text-xs text-muted-foreground">
            Public staff registration is disabled. New staff accounts must be provisioned through an
            authorized Administrator invitation.{" "}
            <Link to="/login" className="font-medium text-primary hover:underline">
              Customer Portal Sign-In
            </Link>
          </p>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
