import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  RefreshCw,
  Scale,
  ShieldAlert,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiRequest, ApiClientError } from "@/lib/api";

interface IntegrationStatusItem {
  integration_key: string;
  name: string;
  category: string;
  configured: boolean;
  enabled: boolean;
  status: string;
  checked_at: string;
  safe_note: string;
}

interface BackgroundJobHealthItem {
  job_group: string;
  pending_or_active: number;
  completed: number;
  failed: number;
}

interface PlatformOverviewResponse {
  generated_at: string;
  platform_status: string;
  database_status: string;
  database_latency_ms: number | null;
  storage_status: string;
  auth_status: string;
  payment_status: string;
  ai_runtime_status: string;
  ocr_status: string;
  active_admins_count: number;
  active_super_admins_count: number;
  open_security_incidents_count: number;
  open_alerts_count: number;
  active_maintenance_count: number;
  integrations: IntegrationStatusItem[];
  background_jobs: BackgroundJobHealthItem[];
}

interface AdminDirectoryItem {
  user_id: string;
  employee_code: string;
  full_name: string;
  work_email: string;
  role: string;
  account_status: string;
  mfa_required: boolean;
}

interface SecurityIncidentItem {
  id: string;
  incident_reference: string;
  category: string;
  severity: string;
  status: string;
  affected_service: string;
  title: string;
  description: string;
  resolution_summary: string | null;
  detected_at: string;
}

interface SecurityOverviewResponse {
  generated_at: string;
  mfa_enforced_for_admins: boolean;
  auth_provider: string;
  open_incidents_count: number;
  critical_or_high_count: number;
  recent_failed_audits_note: string;
  incidents: SecurityIncidentItem[];
}

interface MaintenanceWindowItem {
  id: string;
  window_reference: string;
  title: string;
  status: string;
  maintenance_mode_enabled: boolean;
  scheduled_start: string;
  scheduled_end: string;
}

interface BackupOversightResponse {
  checked_at: string;
  backup_provider: string;
  management_mode: string;
  automated_backups_verified: boolean;
  last_backup_status: string;
  last_backup_at: string | null;
  note: string;
}

interface GlobalAuditItem {
  id: string;
  source: string;
  actor_id: string | null;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  created_at: string;
}

export function SuperAdminSystemHealthWorkspace() {
  const queryClient = useQueryClient();
  const [maintTitle, setMaintTitle] = useState("Scheduled DB Maintenance");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const overviewQuery = useQuery<PlatformOverviewResponse>({
    queryKey: ["sa-platform-overview"],
    queryFn: () => apiRequest<PlatformOverviewResponse>("/super-admin/platform/overview"),
  });

  const maintQuery = useQuery<MaintenanceWindowItem[]>({
    queryKey: ["sa-maintenance"],
    queryFn: () => apiRequest<MaintenanceWindowItem[]>("/super-admin/maintenance"),
  });

  const backupsQuery = useQuery<BackupOversightResponse>({
    queryKey: ["sa-backups"],
    queryFn: () => apiRequest<BackupOversightResponse>("/super-admin/backups"),
  });

  const createMaintMutation = useMutation({
    mutationFn: () => {
      const start = new Date();
      const end = new Date(start.getTime() + 60 * 60 * 1000);
      return apiRequest<MaintenanceWindowItem>("/super-admin/maintenance", {
        method: "POST",
        body: JSON.stringify({
          title: maintTitle.trim(),
          description: "Controlled Super Admin maintenance window",
          affected_services: ["api", "database"],
          scheduled_start: start.toISOString(),
          scheduled_end: end.toISOString(),
          enable_maintenance_mode: false,
        }),
      });
    },
    onSuccess: (m) => {
      setErr(null);
      setMsg(`Scheduled maintenance window ${m.window_reference}.`);
      void queryClient.invalidateQueries({ queryKey: ["sa-maintenance"] });
      void queryClient.invalidateQueries({ queryKey: ["sa-platform-overview"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to schedule maintenance."),
  });

  const toggleMaintMutation = useMutation({
    mutationFn: ({ id, status, mode }: { id: string; status: string; mode: boolean }) =>
      apiRequest<MaintenanceWindowItem>(`/super-admin/maintenance/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, maintenance_mode_enabled: mode }),
      }),
    onSuccess: (m) => {
      setErr(null);
      setMsg(`Maintenance ${m.window_reference} is now ${m.status}.`);
      void queryClient.invalidateQueries({ queryKey: ["sa-maintenance"] });
      void queryClient.invalidateQueries({ queryKey: ["sa-platform-overview"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Maintenance update failed."),
  });

  const ov = overviewQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold">Platform Health, Integrations &amp; Maintenance</h2>
          <p className="text-sm text-muted-foreground">
            {ov
              ? `Overall Status: ${ov.platform_status} • Checked ${new Date(ov.generated_at).toLocaleString()}`
              : "Checking platform services..."}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void overviewQuery.refetch()}>
          <RefreshCw className="mr-1.5 h-4 w-4" />
          Refresh Health
        </Button>
      </div>

      {msg && (
        <Alert>
          <CheckCircle2 className="h-4 w-4" />
          <AlertTitle>Platform Update</AlertTitle>
          <AlertDescription>{msg}</AlertDescription>
        </Alert>
      )}
      {err && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Error</AlertTitle>
          <AlertDescription>{err}</AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 sm:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Platform Status</CardTitle>
          </CardHeader>
          <CardContent>
            <Badge variant={ov?.platform_status === "HEALTHY" ? "secondary" : "destructive"}>
              {ov?.platform_status ?? "..."}
            </Badge>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Database Ping</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-lg font-bold">
              {ov ? `${ov.database_status} (${ov.database_latency_ms ?? "-"}ms)` : "..."}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Active Admins / Super Admins</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-lg font-bold">
              {ov ? `${ov.active_admins_count} / ${ov.active_super_admins_count}` : "..."}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Open Incidents / Alerts</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-lg font-bold">
              {ov ? `${ov.open_security_incidents_count} / ${ov.open_alerts_count}` : "..."}
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Activity className="h-4 w-4" />
            Integration &amp; Dependency Health (Secrets Redacted)
          </CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b text-xs uppercase text-muted-foreground">
                <th className="py-2 pr-4">Integration</th>
                <th className="py-2 pr-4">Category</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2">Diagnostic Note</th>
              </tr>
            </thead>
            <tbody>
              {(ov?.integrations ?? []).map((ig) => (
                <tr key={ig.integration_key} className="border-b last:border-0">
                  <td className="py-2 pr-4 font-medium">{ig.name}</td>
                  <td className="py-2 pr-4 capitalize">{ig.category}</td>
                  <td className="py-2 pr-4">
                    <Badge variant={ig.status === "UNAVAILABLE" ? "destructive" : "secondary"}>
                      {ig.status}
                    </Badge>
                  </td>
                  <td className="py-2 text-xs text-muted-foreground">{ig.safe_note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Background Job Queues</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {(ov?.background_jobs ?? []).map((jb) => (
              <div key={jb.job_group} className="flex items-center justify-between rounded border px-3 py-2">
                <span className="font-medium">{jb.job_group}</span>
                <span className="text-xs text-muted-foreground">
                  Active: {jb.pending_or_active} • Done: {jb.completed} • Failed: {jb.failed}
                </span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Database className="h-4 w-4" />
              Backup &amp; Recovery Oversight
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            {backupsQuery.data && (
              <>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Provider:</span>
                  <strong>{backupsQuery.data.backup_provider}</strong>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Mode:</span>
                  <Badge variant="outline">{backupsQuery.data.management_mode}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">{backupsQuery.data.note}</p>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Wrench className="h-4 w-4" />
            Maintenance Windows
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex gap-2">
            <Input
              value={maintTitle}
              onChange={(e) => setMaintTitle(e.target.value)}
              placeholder="Maintenance window title"
            />
            <Button onClick={() => createMaintMutation.mutate()}>Schedule Window</Button>
          </div>
          <div className="space-y-2">
            {(maintQuery.data ?? []).map((mw) => (
              <div key={mw.id} className="flex flex-wrap items-center justify-between gap-2 rounded border px-3 py-2 text-sm">
                <div>
                  <span className="font-mono text-xs">{mw.window_reference}</span>{" "}
                  <strong>{mw.title}</strong>{" "}
                  <Badge variant="secondary">{mw.status}</Badge>
                </div>
                <div className="flex gap-2">
                  {mw.status === "SCHEDULED" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => toggleMaintMutation.mutate({ id: mw.id, status: "ACTIVE", mode: true })}
                    >
                      Activate
                    </Button>
                  )}
                  {mw.status === "ACTIVE" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => toggleMaintMutation.mutate({ id: mw.id, status: "COMPLETED", mode: false })}
                    >
                      Complete
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export function SuperAdminSecurityWorkspace() {
  const queryClient = useQueryClient();
  const [incTitle, setIncTitle] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const secQuery = useQuery<SecurityOverviewResponse>({
    queryKey: ["sa-security-overview"],
    queryFn: () => apiRequest<SecurityOverviewResponse>("/super-admin/security/overview"),
  });

  const adminsQuery = useQuery<AdminDirectoryItem[]>({
    queryKey: ["sa-administrators"],
    queryFn: () => apiRequest<AdminDirectoryItem[]>("/super-admin/administrators"),
  });

  const createIncMutation = useMutation({
    mutationFn: () =>
      apiRequest<SecurityIncidentItem>("/super-admin/security/incidents", {
        method: "POST",
        body: JSON.stringify({
          category: "suspicious_activity",
          severity: "MEDIUM",
          affected_service: "auth",
          title: incTitle.trim(),
          description: "Logged by Super Admin security review",
        }),
      }),
    onSuccess: (inc) => {
      setErr(null);
      setMsg(`Logged security incident ${inc.incident_reference}.`);
      setIncTitle("");
      void queryClient.invalidateQueries({ queryKey: ["sa-security-overview"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to create incident."),
  });

  const adminStatusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "active" | "suspended" | "deactivated" }) =>
      apiRequest<AdminDirectoryItem>(`/super-admin/administrators/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ account_status: status, reason: `Super Admin set ${status}` }),
      }),
    onSuccess: (a) => {
      setErr(null);
      setMsg(`Administrator ${a.full_name} is now ${a.account_status}.`);
      void queryClient.invalidateQueries({ queryKey: ["sa-administrators"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Admin status update blocked."),
  });

  return (
    <div className="space-y-6">
      {msg && (
        <Alert>
          <CheckCircle2 className="h-4 w-4" />
          <AlertDescription>{msg}</AlertDescription>
        </Alert>
      )}
      {err && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{err}</AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldCheck className="h-4 w-4" />
            Security Posture &amp; Incident Management
          </CardTitle>
          <CardDescription>
            {secQuery.data
              ? `${secQuery.data.auth_provider} • Open Incidents: ${secQuery.data.open_incidents_count}`
              : "Loading security overview..."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex gap-2">
            <Input
              value={incTitle}
              onChange={(e) => setIncTitle(e.target.value)}
              placeholder="Log security incident title..."
            />
            <Button onClick={() => createIncMutation.mutate()} disabled={!incTitle.trim()}>
              Log Incident
            </Button>
          </div>
          <div className="space-y-2">
            {(secQuery.data?.incidents ?? []).map((inc) => (
              <div key={inc.id} className="flex items-center justify-between rounded border px-3 py-2 text-sm">
                <div>
                  <span className="font-mono text-xs">{inc.incident_reference}</span>{" "}
                  <strong>{inc.title}</strong>
                </div>
                <div className="flex gap-2">
                  <Badge variant={inc.severity === "CRITICAL" ? "destructive" : "outline"}>
                    {inc.severity}
                  </Badge>
                  <Badge variant="secondary">{inc.status}</Badge>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldAlert className="h-4 w-4" />
            Administrator Directory &amp; Lockout Protection
          </CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b text-xs uppercase text-muted-foreground">
                <th className="py-2 pr-4">Name</th>
                <th className="py-2 pr-4">Email</th>
                <th className="py-2 pr-4">Role</th>
                <th className="py-2 pr-4">Status</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(adminsQuery.data ?? []).map((a) => (
                <tr key={a.user_id} className="border-b last:border-0">
                  <td className="py-2 pr-4 font-medium">{a.full_name}</td>
                  <td className="py-2 pr-4">{a.work_email}</td>
                  <td className="py-2 pr-4">{a.role}</td>
                  <td className="py-2 pr-4">
                    <Badge variant="secondary">{a.account_status}</Badge>
                  </td>
                  <td className="flex gap-1 py-2">
                    {a.account_status === "active" ? (
                      <Button
                        size="sm"
                        variant="destructive"
                        onClick={() => adminStatusMutation.mutate({ id: a.user_id, status: "suspended" })}
                      >
                        Suspend
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => adminStatusMutation.mutate({ id: a.user_id, status: "active" })}
                      >
                        Activate
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

export function SuperAdminGlobalAuditWorkspace() {
  const auditQuery = useQuery<GlobalAuditItem[]>({
    queryKey: ["sa-global-audit"],
    queryFn: () => apiRequest<GlobalAuditItem[]>("/super-admin/audit"),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Scale className="h-4 w-4" />
          Global Platform Audit History
        </CardTitle>
        <CardDescription>
          Unified append-only administrative and financial audit events (secrets redacted).
        </CardDescription>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b text-xs uppercase text-muted-foreground">
              <th className="py-2 pr-4">Source</th>
              <th className="py-2 pr-4">Action</th>
              <th className="py-2 pr-4">Actor Role</th>
              <th className="py-2 pr-4">Resource</th>
              <th className="py-2">Timestamp</th>
            </tr>
          </thead>
          <tbody>
            {(auditQuery.data ?? []).map((ev) => (
              <tr key={ev.id} className="border-b last:border-0">
                <td className="py-2 pr-4">
                  <Badge variant="outline">{ev.source}</Badge>
                </td>
                <td className="py-2 pr-4 font-mono text-xs">{ev.action}</td>
                <td className="py-2 pr-4">{ev.actor_role}</td>
                <td className="py-2 pr-4 text-xs">
                  {ev.resource_type} {ev.resource_id ? `(${ev.resource_id.slice(0, 8)})` : ""}
                </td>
                <td className="py-2 text-xs text-muted-foreground">
                  {new Date(ev.created_at).toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </CardContent>
    </Card>
  );
}
