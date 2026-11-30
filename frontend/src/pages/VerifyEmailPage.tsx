import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { MailCheck } from "lucide-react";
import { AuthLayout } from "@/components/AuthLayout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useAuth } from "@/contexts/AuthContext";
import { env } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";
import { maskEmail } from "@/lib/utils";

export function VerifyEmailPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { user, refreshAuth } = useAuth();
  const supabase = getSupabaseClient();

  const targetEmail = user?.email || searchParams.get("email") || "";
  const [cooldown, setCooldown] = useState(0);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setInterval(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [cooldown]);

  const handleResend = async () => {
    if (!targetEmail) {
      setErrorMessage("Please sign in or register again to resend verification email.");
      return;
    }
    setErrorMessage(null);
    setStatusMessage(null);

    const { error } = await supabase.auth.resend({
      type: "signup",
      email: targetEmail,
      options: { emailRedirectTo: `${env.appUrl}/auth/callback` },
    });
    if (error) {
      setErrorMessage("Unable to resend right now. Please wait a minute before trying again.");
      return;
    }
    setCooldown(60);
    setStatusMessage("A new verification link has been sent. Please check your inbox and spam folder.");
  };

  const handleCheckStatus = async () => {
    setChecking(true);
    setErrorMessage(null);
    try {
      const { data } = await supabase.auth.refreshSession();
      if (data.user?.email_confirmed_at) {
        await refreshAuth();
        navigate("/onboarding");
      } else {
        setStatusMessage("Verification not detected yet. Click the link in your email first.");
      }
    } finally {
      setChecking(false);
    }
  };

  return (
    <AuthLayout
      title="Verify your email address"
      subtitle="Email verification protects your policies and claim notifications"
    >
      <Card>
        <CardContent className="pt-6 space-y-5">
          <div className="flex items-center gap-3 rounded-md bg-secondary p-4">
            <MailCheck className="h-6 w-6 text-primary shrink-0" aria-hidden="true" />
            <div className="text-sm">
              <p className="font-medium">Verification pending for</p>
              <p className="font-mono text-xs text-muted-foreground">{maskEmail(targetEmail)}</p>
            </div>
          </div>

          {statusMessage && (
            <Alert variant="info">
              <AlertDescription>{statusMessage}</AlertDescription>
            </Alert>
          )}
          {errorMessage && (
            <Alert variant="destructive">
              <AlertDescription>{errorMessage}</AlertDescription>
            </Alert>
          )}

          <div className="space-y-2.5">
            <Button className="w-full" onClick={handleCheckStatus} isLoading={checking}>
              I have verified my email
            </Button>
            <Button
              type="button"
              variant="outline"
              className="w-full"
              disabled={cooldown > 0}
              onClick={handleResend}
            >
              {cooldown > 0 ? `Resend email in ${cooldown}s` : "Resend verification email"}
            </Button>
          </div>

          <p className="text-center text-xs text-muted-foreground">
            Need to use a different email?{" "}
            <Link to="/register" className="font-semibold text-primary hover:underline">
              Register again
            </Link>{" "}
            or{" "}
            <Link to="/login" className="font-semibold text-primary hover:underline">
              Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
