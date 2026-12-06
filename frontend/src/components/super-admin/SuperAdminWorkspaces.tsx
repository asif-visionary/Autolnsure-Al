import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, AlertTriangle, CheckCircle2, ShieldAlert, Sliders, UserPlus, XCircle } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiRequest, ApiClientError } from "@/lib/api";
import type { ApprovalRequestItem, FeatureFlagItem, SuperAdminDashboardData } from "@/types/admin";

/* -------------------------------------------------------------------------
 * 1. Super Admin Global Dashboard & System Health
 * ------------------------------------------------------------------------- */
export function SuperAdminDashboardWorkspace() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["super-admin-dashboard"],
    queryFn: () => apiRequest<SuperAdminDashboardData>("/super-admin/dashboard"),
  });

  if (isLoading) return <p className="text-sm text-muted-foreground">Loading global governance telemetry...</p>;
  if (error || !data) {
    return (
      <Alert variant="destructive">
        <AlertTriangle className="h-4 w-4" />
        <AlertTitle>Governance Dashboard Unavailable</AlertTitle>
        <AlertDescription className="flex items-center justify-between">
          <span>Unable to load Super Admin metrics.</span>
          <Button size="sm" variant="outline" onClick={() => void refetch()}>Retry</Button>
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-4">
        <Card><CardHeader className="pb-2"><CardTitle className="text-xs text-muted-foreground">Customers</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold">{data.total_customers}</p></CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-xs text-muted-foreground">Total Employees</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold">{data.total_employees}</p></CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-xs text-muted-foreground">Admins / Super Admins</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold">{data.admin_accounts} / {data.super_admin_accounts}</p></CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-xs text-muted-foreground">Pending Approvals</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold text-amber-600">{data.pending_approvals}</p></CardContent></Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Activity className="h-4 w-4 text-primary" />
            Platform Infrastructure &amp; Security Health
          </CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-3 text-xs">
          <div className="rounded border p-3"><strong>API:</strong> <Badge variant="secondary">{data.system_health.api}</Badge></div>
          <div className="rounded border p-3"><strong>Database:</strong> <Badge variant="secondary">{data.system_health.database}</Badge></div>
          <div className="rounded border p-3"><strong>AI Provider:</strong> <Badge variant="outline">{data.system_health.ai_provider}</Badge></div>
          <div className="rounded border p-3"><strong>Storage:</strong> <Badge variant="outline">{data.system_health.storage_backend}</Badge></div>
          <div className="rounded border p-3"><strong>Payments:</strong> <Badge variant="outline">{data.system_health.payment_gateway_mode}</Badge></div>
          <div className="rounded border p-3"><strong>Security Alerts:</strong> <Badge variant={data.security_alerts_count > 0 ? "destructive" : "secondary"}>{data.security_alerts_count}</Badge></div>
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 2. Privileged Admin Account Management & Emergency Revocation
 * ------------------------------------------------------------------------- */
export function SuperAdminAdminsWorkspace() {
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [roleCode, setRoleCode] = useState<"admin" | "super_admin">("admin");
  const [revokeUserId, setRevokeUserId] = useState("");
  const [revokeReason, setRevokeReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const inviteMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ email: string; role_code: string }>("/super-admin/admins/invite", {
        method: "POST",
        body: JSON.stringify({ email, full_name: fullName, role_code: roleCode }),
      }),
    onSuccess: (res) => {
      setMsg(`Privileged invitation created for ${res.email} (${res.role_code}).`);
      setErr(null);
      setEmail("");
      setFullName("");
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Invitation failed."),
  });

  const revokeMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/super-admin/admins/${revokeUserId}/revoke`, {
        method: "POST",
        body: JSON.stringify({ reason: revokeReason }),
      }),
    onSuccess: () => {
      setMsg("Emergency access revocation executed and sessions invalidated.");
      setErr(null);
      setRevokeUserId("");
      setRevokeReason("");
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Revocation failed."),
  });

  return (
    <div className="space-y-6">
      {msg && <Alert><CheckCircle2 className="h-4 w-4" /><AlertDescription>{msg}</AlertDescription></Alert>}
      {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base"><UserPlus className="h-4 w-4" />Invite Privileged Administrator</CardTitle>
          <CardDescription>Only Super Administrators can invite Admin or Super Admin accounts</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="grid gap-3 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); if (email && fullName) inviteMutation.mutate(); }}>
            <Input type="email" placeholder="Admin email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Input placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            <select aria-label="Privileged role" value={roleCode} onChange={(e) => setRoleCode(e.target.value as "admin" | "super_admin")} className="h-9 rounded-md border bg-background px-2 text-xs">
              <option value="admin">Administrator</option>
              <option value="super_admin">Super Administrator</option>
            </select>
            <Button type="submit" disabled={inviteMutation.isPending}>Invite Privileged User</Button>
          </form>
        </CardContent>
      </Card>

      <Card className="border-destructive/40">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base text-destructive"><ShieldAlert className="h-4 w-4" />Emergency Access Revocation</CardTitle>
          <CardDescription>Immediately suspends account and invalidates all active JWT sessions</CardDescription>
        </CardHeader>
        <CardContent>
          <form className="grid gap-3 sm:grid-cols-3" onSubmit={(e) => { e.preventDefault(); if (revokeUserId && revokeReason.length >= 5) revokeMutation.mutate(); }}>
            <Input placeholder="Target User UUID" value={revokeUserId} onChange={(e) => setRevokeUserId(e.target.value)} />
            <Input placeholder="Security reason (min 5 chars)" value={revokeReason} onChange={(e) => setRevokeReason(e.target.value)} />
            <Button type="submit" variant="destructive" disabled={revokeMutation.isPending}>Revoke Access Immediately</Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 3. Feature Flags & Global Configuration
 * ------------------------------------------------------------------------- */
export function SuperAdminConfigWorkspace() {
  const queryClient = useQueryClient();
  const [flagKey, setFlagKey] = useState("");
  const [flagName, setFlagName] = useState("");
  const [enabled, setEnabled] = useState(true);

  const flagsQuery = useQuery({
    queryKey: ["super-admin-flags"],
    queryFn: () => apiRequest<FeatureFlagItem[]>("/super-admin/feature-flags"),
  });

  const upsertFlag = useMutation({
    mutationFn: () =>
      apiRequest(`/super-admin/feature-flags/${flagKey}`, {
        method: "PUT",
        body: JSON.stringify({ name: flagName || flagKey, enabled, environment: "all" }),
      }),
    onSuccess: () => {
      setFlagKey("");
      setFlagName("");
      void queryClient.invalidateQueries({ queryKey: ["super-admin-flags"] });
    },
  });

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2 text-base"><Sliders className="h-4 w-4" />Feature Flags</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <form className="grid gap-2 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); if (flagKey) upsertFlag.mutate(); }}>
            <Input placeholder="flag_key (e.g. maintenance_mode)" value={flagKey} onChange={(e) => setFlagKey(e.target.value)} />
            <Input placeholder="Display Name" value={flagName} onChange={(e) => setFlagName(e.target.value)} />
            <select aria-label="Flag state" value={enabled ? "true" : "false"} onChange={(e) => setEnabled(e.target.value === "true")} className="h-9 rounded-md border bg-background px-2 text-xs">
              <option value="true">Enabled</option>
              <option value="false">Disabled</option>
            </select>
            <Button type="submit">Save Flag</Button>
          </form>

          {(flagsQuery.data ?? []).map((f) => (
            <div key={f.id} className="flex items-center justify-between rounded border p-3 text-xs">
              <div>
                <p className="font-semibold">{f.name} (<span className="font-mono">{f.flag_key}</span>)</p>
                <p className="text-muted-foreground">Env: {f.environment}</p>
              </div>
              <Badge variant={f.enabled ? "secondary" : "outline"}>{f.enabled ? "Enabled" : "Disabled"}</Badge>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 4. Maker-Checker Approval Queue
 * ------------------------------------------------------------------------- */
export function SuperAdminApprovalsWorkspace() {
  const queryClient = useQueryClient();
  const [err, setErr] = useState<string | null>(null);
  const approvalsQuery = useQuery({
    queryKey: ["super-admin-approvals"],
    queryFn: () => apiRequest<ApprovalRequestItem[]>("/super-admin/approvals"),
  });

  const decideMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      apiRequest(`/super-admin/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, note: `Super Admin governance ${decision}` }),
      }),
    onSuccess: () => {
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["super-admin-approvals"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Approval action failed."),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Maker-Checker Approval Requests</CardTitle>
        <CardDescription>Self-approvals are strictly blocked by backend policy</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}
        {(approvalsQuery.data ?? []).length === 0 ? (
          <p className="text-sm text-muted-foreground">No approval requests in queue.</p>
        ) : (
          (approvalsQuery.data ?? []).map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3 text-xs">
              <div>
                <p className="font-semibold">{a.summary}</p>
                <p className="text-muted-foreground">{a.request_type} • {a.resource_type}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={a.status === "pending" ? "outline" : "secondary"}>{a.status}</Badge>
                {a.status === "pending" && (
                  <>
                    <Button size="sm" onClick={() => decideMutation.mutate({ id: a.id, decision: "approved" })}>
                      <CheckCircle2 className="mr-1 h-3.5 w-3.5" />Approve
                    </Button>
                    <Button size="sm" variant="destructive" onClick={() => decideMutation.mutate({ id: a.id, decision: "rejected" })}>
                      <XCircle className="mr-1 h-3.5 w-3.5" />Reject
                    </Button>
                  </>
                )}
              </div>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}
