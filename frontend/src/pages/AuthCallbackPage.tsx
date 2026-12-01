import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { AuthLayout } from "@/components/AuthLayout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useAuth } from "@/contexts/AuthContext";
import { getRoleDashboardPath, normalizeRole } from "@/lib/roles";
import { getSupabaseClient } from "@/lib/supabase";

export function AuthCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { syncBackendSession, syncError } = useAuth();
  const supabase = getSupabaseClient();

  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    (async () => {
      const oauthError = searchParams.get("error");
      const errorDesc = searchParams.get("error_description");
      if (oauthError) {
        if (active) {
          setErrorMsg(
            errorDesc ||
              "Sign-in was cancelled or denied by the provider. You can try again safely."
          );
        }
        return;
      }

      const code = searchParams.get("code");
      const tokenHash = searchParams.get("token_hash");
      const type = searchParams.get("type");

      if (code) {
        const { data, error } = await supabase.auth.exchangeCodeForSession(code);
        if (error) {
          if (active) {
            setErrorMsg(
              "Your verification or sign-in link expired or is invalid. Please request a fresh link."
            );
          }
          return;
        }
        if (type === "recovery") {
          navigate("/reset-password", { replace: true });
          return;
        }
        const { data: userCheck, error: userErr } = await supabase.auth.getUser();
        const verifiedUser = userCheck?.user;
        if (userErr || !verifiedUser?.id || !data.session?.access_token) {
          if (active) {
            setErrorMsg("Unable to verify your authenticated Google user session. Please try again.");
          }
          return;
        }

        const provider =
          typeof verifiedUser.app_metadata?.provider === "string"
            ? verifiedUser.app_metadata.provider
            : undefined;
        const metaFullName =
          typeof verifiedUser.user_metadata?.full_name === "string"
            ? verifiedUser.user_metadata.full_name
            : typeof verifiedUser.user_metadata?.name === "string"
              ? verifiedUser.user_metadata.name
              : undefined;
        const ctx = await syncBackendSession(data.session.access_token, {
          provider,
          display_name: metaFullName,
        });
        if (!ctx) {
          if (active) {
            setErrorMsg(
              "Unable to finish account setup. Ensure your sign-in provider shares a verified email address."
            );
          }
          return;
        }
        const { data: aalData } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
        if (aalData && aalData.nextLevel === "aal2" && aalData.currentLevel !== "aal2") {
          navigate("/mfa/challenge", { replace: true });
          return;
        }
        if (!ctx.email_verified) {
          navigate(`/verify-email?email=${encodeURIComponent(ctx.email || "")}`, { replace: true });
          return;
        }
        const role = normalizeRole(ctx.role);
        if (role !== "customer") {
          navigate(getRoleDashboardPath(role), { replace: true });
          return;
        }
        navigate(ctx.onboarding_completed ? "/customer/dashboard" : "/onboarding", { replace: true });
        return;
      }

      if (tokenHash && type) {
        const { data, error } = await supabase.auth.verifyOtp({
          token_hash: tokenHash,
          type: type as "signup" | "recovery" | "email" | "magiclink" | "email_change",
        });
        if (error) {
          if (active) {
            setErrorMsg("Verification link is invalid or has already been used.");
          }
          return;
        }
        if (type === "recovery") {
          navigate("/reset-password", { replace: true });
          return;
        }
        if (data.session?.access_token) {
          const ctx = await syncBackendSession(data.session.access_token);
          if (ctx) {
            const role = normalizeRole(ctx.role);
            navigate(
              role !== "customer" || ctx.onboarding_completed
                ? getRoleDashboardPath(role)
                : "/onboarding",
              { replace: true }
            );
            return;
          }
        }
        navigate("/login", { replace: true });
        return;
      }

      // Existing session fallback if already exchanged
      const { data: existing } = await supabase.auth.getSession();
      if (existing.session?.access_token) {
        const ctx = await syncBackendSession(existing.session.access_token);
        if (ctx) {
          const role = normalizeRole(ctx.role);
          navigate(
            role !== "customer" || ctx.onboarding_completed
              ? getRoleDashboardPath(role)
              : "/onboarding",
            { replace: true }
          );
          return;
        }
      }

      if (active) {
        setErrorMsg("Missing authorization parameters. Please return to sign in.");
      }
    })();

    return () => {
      active = false;
    };
  }, [navigate, searchParams, supabase, syncBackendSession]);

  return (
    <AuthLayout
      title="Completing authentication"
      subtitle="Verifying your secure session with AutoInsure AI"
    >
      <Card>
        <CardContent className="pt-6 space-y-4">
          {errorMsg || syncError ? (
            <>
              <Alert variant="destructive">
                <AlertTitle>Authentication could not complete</AlertTitle>
                <AlertDescription>{syncError || errorMsg}</AlertDescription>
              </Alert>
              <Button asChild className="w-full">
                <Link to="/login">Return to sign in</Link>
              </Button>
            </>
          ) : (
            <div className="flex flex-col items-center justify-center py-8 gap-3 text-sm text-muted-foreground">
              <Loader2 className="h-8 w-8 animate-spin text-primary" aria-hidden="true" />
              <p>Finalizing secure sign-in...</p>
            </div>
          )}
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
