import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { Factor, UserIdentity } from "@supabase/supabase-js";
import { KeyRound, Link2, LogOut, ShieldCheck, Smartphone, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { env } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";

interface SecuritySettingsPayload {
  user_id: string;
  email: string | null;
  email_verified: boolean;
  phone_e164: string | null;
  phone_verified: boolean;
  aal: string;
  role: string;
  account_status: string;
  onboarding_completed: boolean;
  sessions_revoked_after: string | null;
  consents: Array<{
    id: string;
    consent_type: string;
    consent_version: string;
    granted: boolean;
    granted_at: string;
  }>;
}

interface SecurityActivityPayload {
  items: Array<{
    id: string;
    event_type: string;
    provider: string | null;
    event_time: string;
    outcome: string;
  }>;
  total_items: number;
  note: string;
}

export function SecuritySettingsPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const supabase = getSupabaseClient();
  const { authContext, signOut, signOutAll, refreshAuth } = useAuth();

  const [factors, setFactors] = useState<Factor[]>([]);
  const [identities, setIdentities] = useState<UserIdentity[]>([]);
  const [enrollData, setEnrollData] = useState<{
    id: string;
    qrCode: string;
    secret: string;
  } | null>(null);
  const [totpVerifyCode, setTotpVerifyCode] = useState("");
  const [friendlyName, setFriendlyName] = useState("Authenticator App");
  const [mfaMsg, setMfaMsg] = useState<string | null>(null);
  const [mfaError, setMfaError] = useState<string | null>(null);
  const [mfaBusy, setMfaBusy] = useState(false);

  const settingsQuery = useQuery({
    queryKey: ["security-settings"],
    queryFn: () => apiRequest<SecuritySettingsPayload>("/customer/security/settings"),
  });

  const activityQuery = useQuery({
    queryKey: ["security-activity"],
    queryFn: () => apiRequest<SecurityActivityPayload>("/customer/security/activity?limit=20"),
  });

  const loadSupabaseSecurityState = useCallback(async () => {
    const [mfaRes, idRes] = await Promise.all([
      supabase.auth.mfa.listFactors(),
      supabase.auth.getUserIdentities(),
    ]);
    if (mfaRes.data) setFactors(mfaRes.data.totp);
    if (idRes.data) setIdentities(idRes.data.identities);
  }, [supabase]);

  useEffect(() => {
    void loadSupabaseSecurityState();
  }, [loadSupabaseSecurityState]);

  const startTotpEnrollment = async () => {
    setMfaError(null);
    setMfaMsg(null);
    setMfaBusy(true);
    try {
      const { data, error } = await supabase.auth.mfa.enroll({
        factorType: "totp",
        issuer: "AutoInsure AI",
        friendlyName: friendlyName.trim() || "Authenticator App",
      });
      if (error || !data) {
        setMfaError("Could not start MFA enrollment. Please try again.");
        return;
      }
      setEnrollData({
        id: data.id,
        qrCode: data.totp.qr_code,
        secret: data.totp.secret,
      });
    } finally {
      setMfaBusy(false);
    }
  };

  const confirmTotpEnrollment = async () => {
    if (!enrollData || totpVerifyCode.trim().length !== 6) {
      setMfaError("Enter the 6-digit code shown in your authenticator app.");
      return;
    }
    setMfaError(null);
    setMfaBusy(true);
    try {
      const { data: ch, error: chErr } = await supabase.auth.mfa.challenge({
        factorId: enrollData.id,
      });
      if (chErr || !ch) {
        setMfaError("Failed to create verification challenge.");
        return;
      }
      const { error: verErr } = await supabase.auth.mfa.verify({
        factorId: enrollData.id,
        challengeId: ch.id,
        code: totpVerifyCode.trim(),
      });
      if (verErr) {
        setMfaError("Invalid authenticator code. Please verify your device time and try again.");
        return;
      }

      await apiRequest("/auth/events", {
        method: "POST",
        body: JSON.stringify({ event_type: "mfa_enrolled", outcome: "success" }),
      });
      setEnrollData(null);
      setTotpVerifyCode("");
      setMfaMsg("Authenticator MFA is now active on your account.");
      await Promise.all([loadSupabaseSecurityState(), refreshAuth()]);
      await queryClient.invalidateQueries({ queryKey: ["security-activity"] });
    } catch (err) {
      setMfaError(err instanceof ApiClientError ? err.message : "Failed to verify MFA factor.");
    } finally {
      setMfaBusy(false);
    }
  };

  const handleUnenroll = async (factorId: string) => {
    setMfaError(null);
    setMfaMsg(null);
    if (authContext?.aal !== "aal2") {
      setMfaError("Please complete an MFA challenge (AAL2) before removing an enrolled factor.");
      navigate("/mfa/challenge");
      return;
    }
    const { error } = await supabase.auth.mfa.unenroll({ factorId });
    if (error) {
      setMfaError(error.message);
      return;
    }
    await apiRequest("/auth/events", {
      method: "POST",
      body: JSON.stringify({ event_type: "mfa_unenrolled", outcome: "success" }),
    });
    setMfaMsg("MFA factor removed.");
    await Promise.all([loadSupabaseSecurityState(), refreshAuth()]);
    await queryClient.invalidateQueries({ queryKey: ["security-activity"] });
  };

  const handleLinkIdentity = async (provider: "google" | "github") => {
    setMfaError(null);
    if (!env.enableIdentityLinking) {
      setMfaError(
        "Manual identity linking is currently disabled in this environment configuration."
      );
      return;
    }
    const { error } = await supabase.auth.linkIdentity({
      provider,
      options: { redirectTo: `${env.appUrl}/settings/security` },
    });
    if (error) {
      setMfaError("Could not start provider linking. Ensure manual linking is enabled.");
    }
  };

  const handleUnlinkIdentity = async (identity: UserIdentity) => {
    if (identities.length <= 1) {
      setMfaError("You must keep at least one active sign-in method.");
      return;
    }
    const { error } = await supabase.auth.unlinkIdentity(identity);
    if (error) {
      setMfaError(error.message);
      return;
    }
    await apiRequest("/auth/events", {
      method: "POST",
      body: JSON.stringify({
        event_type: "provider_unlinked",
        provider: identity.provider,
        outcome: "success",
      }),
    });
    await loadSupabaseSecurityState();
  };

  const toggleConsent = async (consentType: string, granted: boolean) => {
    await apiRequest("/customer/consents", {
      method: "POST",
      body: JSON.stringify({
        consent_type: consentType,
        consent_version: "2026.1",
        granted,
      }),
    });
    await queryClient.invalidateQueries({ queryKey: ["security-settings"] });
  };

  const latestConsent = (type: string): boolean => {
    const match = settingsQuery.data?.consents.find((c) => c.consent_type === type);
    return match ? match.granted : false;
  };

  return (
    <AppShell title="Account Security & Privacy">
      <div className="space-y-6">
        {mfaError && (
          <Alert variant="destructive">
            <AlertDescription>{mfaError}</AlertDescription>
          </Alert>
        )}
        {mfaMsg && (
          <Alert variant="success">
            <AlertDescription>{mfaMsg}</AlertDescription>
          </Alert>
        )}

        {/* Verification & Identity Overview */}
        <div className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Verification Status</CardTitle>
              <CardDescription>Identity and contact verification standing</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="flex items-center justify-between">
                <span>Email ({authContext?.email || "—"})</span>
                <Badge variant={authContext?.email_verified ? "success" : "warning"}>
                  {authContext?.email_verified ? "Verified" : "Unverified"}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Mobile ({authContext?.phone_e164 || "Not set"})</span>
                <div className="flex items-center gap-2">
                  <Badge variant={authContext?.phone_verified ? "success" : "warning"}>
                    {authContext?.phone_verified ? "Verified" : "Unverified"}
                  </Badge>
                  <Button asChild size="sm" variant="outline">
                    <Link to="/verify-phone">
                      <Smartphone className="h-3.5 w-3.5" />
                      Manage
                    </Link>
                  </Button>
                </div>
              </div>
              <div className="flex items-center justify-between">
                <span>Password & Recovery</span>
                <Button asChild size="sm" variant="outline">
                  <Link to="/forgot-password">Reset password</Link>
                </Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Session Management</CardTitle>
              <CardDescription>Control active sessions across your devices</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="outline"
                  onClick={async () => {
                    await signOut();
                    navigate("/login");
                  }}
                >
                  <LogOut className="h-4 w-4" />
                  Sign out this device
                </Button>

                <AlertDialog>
                  <AlertDialogTrigger asChild>
                    <Button variant="destructive">Sign out all devices</Button>
                  </AlertDialogTrigger>
                  <AlertDialogContent>
                    <AlertDialogHeader>
                      <AlertDialogTitle>Sign out from all sessions?</AlertDialogTitle>
                      <AlertDialogDescription>
                        This immediately invalidates all active tokens and signs out every browser
                        or device logged into your AutoInsure AI account.
                      </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                      <AlertDialogCancel>Cancel</AlertDialogCancel>
                      <AlertDialogAction
                        onClick={async () => {
                          await signOutAll();
                          navigate("/login");
                        }}
                      >
                        Revoke all sessions
                      </AlertDialogAction>
                    </AlertDialogFooter>
                  </AlertDialogContent>
                </AlertDialog>
              </div>
              {settingsQuery.data?.sessions_revoked_after && (
                <p className="text-xs text-muted-foreground">
                  Last global revocation:{" "}
                  {new Date(settingsQuery.data.sessions_revoked_after).toLocaleString()}
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        {/* TOTP MFA Card */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-5 w-5 text-primary" aria-hidden="true" />
              Multi-Factor Authentication (Authenticator App / TOTP)
            </CardTitle>
            <CardDescription>
              Protect sign-ins with Google Authenticator, Microsoft Authenticator, or 1Password.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {factors.filter((f) => f.status === "verified").length > 0 ? (
              <div className="space-y-2">
                {factors
                  .filter((f) => f.status === "verified")
                  .map((f) => (
                    <div
                      key={f.id}
                      className="flex items-center justify-between rounded-md border p-3 text-sm"
                    >
                      <div className="flex items-center gap-2">
                        <ShieldCheck className="h-4 w-4 text-emerald-600" />
                        <span className="font-medium">{f.friendly_name || "Authenticator"}</span>
                        <Badge variant="success">Active</Badge>
                      </div>
                      <AlertDialog>
                        <AlertDialogTrigger asChild>
                          <Button variant="ghost" size="sm" className="text-destructive">
                            <Trash2 className="h-4 w-4" />
                            Remove
                          </Button>
                        </AlertDialogTrigger>
                        <AlertDialogContent>
                          <AlertDialogHeader>
                            <AlertDialogTitle>Remove MFA factor?</AlertDialogTitle>
                            <AlertDialogDescription>
                              Removing this authenticator weakens your account security. Recent MFA
                              verification (AAL2) is required.
                            </AlertDialogDescription>
                          </AlertDialogHeader>
                          <AlertDialogFooter>
                            <AlertDialogCancel>Cancel</AlertDialogCancel>
                            <AlertDialogAction onClick={() => handleUnenroll(f.id)}>
                              Remove factor
                            </AlertDialogAction>
                          </AlertDialogFooter>
                        </AlertDialogContent>
                      </AlertDialog>
                    </div>
                  ))}
              </div>
            ) : (
              !enrollData && (
                <div className="flex flex-wrap items-end gap-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="mfa-name">Device label</Label>
                    <Input
                      id="mfa-name"
                      value={friendlyName}
                      onChange={(e) => setFriendlyName(e.target.value)}
                      className="w-60"
                    />
                  </div>
                  <Button isLoading={mfaBusy} onClick={startTotpEnrollment}>
                    Enroll Authenticator App
                  </Button>
                </div>
              )
            )}

            {enrollData && (
              <div className="grid gap-6 rounded-lg border p-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <p className="text-sm font-medium">1. Scan QR code in your authenticator app</p>
                  <div className="inline-block rounded-md border bg-white p-2">
                    <img
                      src={
                        enrollData.qrCode.startsWith("data:")
                          ? enrollData.qrCode
                          : `data:image/svg+xml;utf8,${encodeURIComponent(enrollData.qrCode)}`
                      }
                      alt="Authenticator app QR code"
                      className="h-44 w-44"
                    />
                  </div>
                  <div className="space-y-1">
                    <p className="text-xs font-medium text-muted-foreground">
                      Or enter setup secret manually:
                    </p>
                    <code className="block break-all rounded bg-secondary p-2 font-mono text-xs">
                      {enrollData.secret}
                    </code>
                  </div>
                </div>
                <div className="space-y-3">
                  <p className="text-sm font-medium">2. Enter the 6-digit verification code</p>
                  <Input
                    inputMode="numeric"
                    maxLength={6}
                    placeholder="123456"
                    className="font-mono tracking-widest"
                    value={totpVerifyCode}
                    onChange={(e) => setTotpVerifyCode(e.target.value.replace(/\D/g, ""))}
                  />
                  <div className="flex gap-2">
                    <Button isLoading={mfaBusy} onClick={confirmTotpEnrollment}>
                      Verify & Activate
                    </Button>
                    <Button variant="ghost" onClick={() => setEnrollData(null)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Connected Identity Providers */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Link2 className="h-5 w-5 text-primary" aria-hidden="true" />
              Connected Sign-In Providers
            </CardTitle>
            <CardDescription>
              {env.enableIdentityLinking
                ? "Manage external OAuth sign-in methods linked to your account."
                : "Manual social account linking is disabled unless enabled in Supabase Auth settings."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {identities.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                Active provider details appear when signed in with a live Supabase session.
              </p>
            ) : (
              identities.map((idn) => (
                <div
                  key={idn.id}
                  className="flex items-center justify-between rounded-md border p-3 text-sm"
                >
                  <div>
                    <span className="font-medium capitalize">{idn.provider}</span>
                    {idn.identity_data?.email && (
                      <span className="ml-2 text-xs text-muted-foreground">
                        ({String(idn.identity_data.email)})
                      </span>
                    )}
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={identities.length <= 1 || !env.enableIdentityLinking}
                    onClick={() => handleUnlinkIdentity(idn)}
                  >
                    Unlink
                  </Button>
                </div>
              ))
            )}
            {env.enableIdentityLinking && (
              <div className="flex flex-wrap gap-2 pt-2">
                {env.enableGoogleOAuth && (
                  <Button size="sm" variant="outline" onClick={() => handleLinkIdentity("google")}>
                    Link Google
                  </Button>
                )}
                {env.enableGitHubOAuth && (
                  <Button size="sm" variant="outline" onClick={() => handleLinkIdentity("github")}>
                    Link GitHub
                  </Button>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Privacy Consent Preferences */}
        <Card>
          <CardHeader>
            <CardTitle>Communication & Privacy Consents</CardTitle>
            <CardDescription>Independent consent preferences (DPDP Act 2023)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {[
              { key: "email_marketing", label: "Receive renewal reminders and tips via email" },
              { key: "sms_alerts", label: "Receive critical SMS account & claim alerts" },
              { key: "ai_assistant_data", label: "Allow InsureMate AI context assistance" },
            ].map((item) => (
              <label key={item.key} className="flex items-center gap-2.5 text-sm">
                <Checkbox
                  checked={latestConsent(item.key)}
                  onCheckedChange={(v) => toggleConsent(item.key, v === true)}
                />
                <span>{item.label}</span>
              </label>
            ))}
          </CardContent>
        </Card>

        {/* Application Login & Security Activity */}
        <Card>
          <CardHeader>
            <CardTitle>Application Login & Security Activity</CardTitle>
            <CardDescription>
              {activityQuery.data?.note ||
                "Application-recorded security events for your customer account."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {activityQuery.isLoading && (
              <p className="text-sm text-muted-foreground">Loading activity...</p>
            )}
            {activityQuery.data && activityQuery.data.items.length === 0 && (
              <p className="text-sm text-muted-foreground">No recorded events yet.</p>
            )}
            {activityQuery.data && activityQuery.data.items.length > 0 && (
              <div className="divide-y rounded-md border">
                {activityQuery.data.items.map((ev) => (
                  <div
                    key={ev.id}
                    className="flex flex-wrap items-center justify-between gap-2 p-3 text-xs"
                  >
                    <div>
                      <span className="font-mono font-medium">{ev.event_type}</span>
                      {ev.provider && (
                        <span className="ml-2 text-muted-foreground">via {ev.provider}</span>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={ev.outcome === "success" ? "success" : "warning"}>
                        {ev.outcome}
                      </Badge>
                      <span className="text-muted-foreground">
                        {new Date(ev.event_time).toLocaleString()}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {settingsQuery.isError && (
              <Alert variant="warning" className="mt-3">
                <AlertTitle>Backend API unreachable</AlertTitle>
                <AlertDescription>
                  Start the FastAPI backend to load consent history and audit events.
                </AlertDescription>
              </Alert>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
