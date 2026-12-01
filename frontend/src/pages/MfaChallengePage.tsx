import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { AuthLayout } from "@/components/AuthLayout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";

export function MfaChallengePage() {
  const navigate = useNavigate();
  const supabase = getSupabaseClient();
  const { syncBackendSession, signOut } = useAuth();

  const [factorId, setFactorId] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      const { data, error } = await supabase.auth.mfa.listFactors();
      if (error) {
        setErrorMsg("Unable to load MFA factors. Please sign in again.");
        return;
      }
      const verifiedTotp = data.totp.find((f) => f.status === "verified");
      if (!verifiedTotp) {
        navigate("/customer/dashboard", { replace: true });
        return;
      }
      setFactorId(verifiedTotp.id);
    })();
  }, [navigate, supabase]);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!factorId || code.trim().length !== 6) {
      setErrorMsg("Enter the 6-digit code from your authenticator app.");
      return;
    }
    setLoading(true);
    setErrorMsg(null);
    try {
      const { data: ch, error: chErr } = await supabase.auth.mfa.challenge({ factorId });
      if (chErr || !ch) {
        setErrorMsg("Could not initiate MFA challenge. Please retry.");
        return;
      }
      const { error: verErr } = await supabase.auth.mfa.verify({
        factorId,
        challengeId: ch.id,
        code: code.trim(),
      });
      if (verErr) {
        try {
          await apiRequest("/auth/events", {
            method: "POST",
            body: JSON.stringify({ event_type: "mfa_challenge_failed", outcome: "failure" }),
          });
        } catch {
          // ignore
        }
        setErrorMsg("Invalid or expired authenticator code. Check your device clock and try again.");
        return;
      }

      const { data: sessionData } = await supabase.auth.getSession();
      const ctx = await syncBackendSession(sessionData.session?.access_token);
      try {
        await apiRequest("/auth/events", {
          method: "POST",
          body: JSON.stringify({ event_type: "mfa_challenge_passed", outcome: "success" }),
        });
      } catch {
        // ignore
      }
      navigate(ctx?.onboarding_completed ? "/dashboard" : "/onboarding", { replace: true });
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout
      title="Two-factor authentication"
      subtitle="Enter the 6-digit code from your authenticator app (Google Authenticator, 1Password, Microsoft Authenticator)"
    >
      <Card>
        <CardContent className="pt-6 space-y-4">
          {errorMsg && (
            <Alert variant="destructive">
              <AlertDescription>{errorMsg}</AlertDescription>
            </Alert>
          )}
          <form onSubmit={handleVerify} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="mfa-code">Authenticator code</Label>
              <Input
                id="mfa-code"
                inputMode="numeric"
                maxLength={6}
                placeholder="123456"
                className="font-mono text-center text-lg tracking-widest"
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              />
            </div>
            <Button type="submit" className="w-full" isLoading={loading} disabled={!factorId}>
              Verify & Continue
            </Button>
          </form>

          <div className="rounded-md border bg-secondary/40 p-3 text-xs text-muted-foreground space-y-1">
            <p className="flex items-center gap-1.5 font-medium text-foreground">
              <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
              Lost access to your authenticator app?
            </p>
            <p>
              Account MFA recovery requires identity verification through customer support to
              prevent unauthorized takeovers.
            </p>
          </div>

          <Button
            type="button"
            variant="ghost"
            className="w-full"
            onClick={async () => {
              await signOut();
              navigate("/login");
            }}
          >
            Cancel and sign out
          </Button>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
