import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bot, Building2, CheckCircle2, Lock, Plus, ShieldCheck } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiRequest, ApiClientError } from "@/lib/api";
import type {
  AdminCustomerItem,
  AdminDashboardData,
  AdminProductItem,
  AIOperationsStatus,
  ConfigVersionItem,
  DepartmentItem,
  DesignationItem,
  RoleMatrixItem,
} from "@/types/admin";
import type { AdminMLOperationsOverview } from "@/types/motorMl";
import type { FraudInvestigationDashboardResponse } from "@/types/fraudInvestigation";
import type { AdminMotorAssessmentsOverview } from "@/types/motorAssessment";

/* -------------------------------------------------------------------------
 * 1. Admin Dashboard Overview (9 Dynamic KPIs + Analytics Breakdowns)
 * ------------------------------------------------------------------------- */
export function AdminOverviewWorkspace() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["admin-dashboard-overview"],
    queryFn: () => apiRequest<AdminDashboardData>("/admin/dashboard"),
  });

  if (isLoading) return <p className="text-sm text-muted-foreground">Loading platform telemetry...</p>;
  if (error || !data) {
    return (
      <Alert variant="destructive">
        <AlertTriangle className="h-4 w-4" />
        <AlertTitle>Dashboard Unavailable</AlertTitle>
        <AlertDescription className="flex items-center justify-between">
          <span>Unable to load administrative metrics.</span>
          <Button size="sm" variant="outline" onClick={() => void refetch()}>Retry</Button>
        </AlertDescription>
      </Alert>
    );
  }

  const kpiCards = [
    { label: "Total Customers", value: data.kpis.total_customers },
    { label: "Active Staff", value: data.kpis.active_staff },
    { label: "Active Policies", value: data.kpis.active_policies },
    { label: "Applications Under Review", value: data.kpis.applications_under_review },
    { label: "Pending Claims", value: data.kpis.pending_claims },
    { label: "Escalated Claims", value: data.kpis.escalated_claims },
    { label: "Documents Awaiting Verification", value: data.kpis.documents_awaiting_verification },
    { label: "Failed Payments", value: data.kpis.failed_payments },
    { label: "Active AI Services", value: data.kpis.active_ai_services },
  ];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {kpiCards.map((k) => (
          <Card key={k.label}>
            <CardHeader className="pb-2">
              <CardTitle className="text-xs font-medium text-muted-foreground">{k.label}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold tabular-nums">{k.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">Policies &amp; Claims by Category</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-xs">
            {(["motor", "health", "life"] as const).map((line) => (
              <div key={line} className="flex items-center justify-between rounded border p-2.5">
                <span className="font-semibold uppercase">{line}</span>
                <div className="flex gap-3">
                  <Badge variant="outline">Policies: {data.breakdowns.policies_by_category[line] ?? 0}</Badge>
                  <Badge variant="secondary">Claims: {data.breakdowns.claims_by_category[line] ?? 0}</Badge>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Recent Audit Events</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {data.recent_audit_events.length === 0 ? (
              <p className="text-sm text-muted-foreground">No audit events recorded yet.</p>
            ) : (
              data.recent_audit_events.map((ev) => (
                <div key={ev.id} className="flex items-center justify-between rounded border px-3 py-1.5 text-xs">
                  <span className="font-mono">{ev.action} ({ev.actor_role})</span>
                  <span className="text-muted-foreground">{new Date(ev.created_at).toLocaleString()}</span>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 2. Customer Management
 * ------------------------------------------------------------------------- */
export function AdminCustomersWorkspace({ globalSearch }: { globalSearch: string }) {
  const queryClient = useQueryClient();
  const customersQuery = useQuery({
    queryKey: ["admin-customers", globalSearch],
    queryFn: () => apiRequest<AdminCustomerItem[]>(`/admin/customers?q=${encodeURIComponent(globalSearch)}`),
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, account_status }: { id: string; account_status: "active" | "suspended" }) =>
      apiRequest(`/admin/customers/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ account_status, reason: `Admin customer status change to ${account_status}` }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin-customers"] }),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Customer Account Oversight</CardTitle>
        <CardDescription>Search customers, review verification status, or suspend compromised accounts</CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        {(customersQuery.data ?? []).map((c) => (
          <div key={c.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3 text-xs">
            <div>
              <p className="font-semibold">{c.display_name ?? "Customer"} ({c.preferred_language.toUpperCase()})</p>
              <p className="text-muted-foreground">
                {c.city ?? "-"}, {c.state ?? "-"} • Policies: {c.policies_count} • Claims: {c.claims_count}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant={c.account_status === "active" ? "secondary" : "destructive"}>{c.account_status}</Badge>
              {c.account_status === "active" ? (
                <Button size="sm" variant="outline" onClick={() => statusMutation.mutate({ id: c.id, account_status: "suspended" })}>Suspend</Button>
              ) : (
                <Button size="sm" variant="outline" onClick={() => statusMutation.mutate({ id: c.id, account_status: "active" })}>Activate</Button>
              )}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------
 * 3. Departments & Designations
 * ------------------------------------------------------------------------- */
export function AdminDepartmentsWorkspace() {
  const queryClient = useQueryClient();
  const [deptCode, setDeptCode] = useState("");
  const [deptName, setDeptName] = useState("");
  const [desigCode, setDesigCode] = useState("");
  const [desigTitle, setDesigTitle] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const deptsQuery = useQuery({
    queryKey: ["admin-departments"],
    queryFn: () => apiRequest<DepartmentItem[]>("/admin/departments"),
  });
  const desigsQuery = useQuery({
    queryKey: ["admin-designations"],
    queryFn: () => apiRequest<DesignationItem[]>("/admin/designations"),
  });

  const createDept = useMutation({
    mutationFn: () =>
      apiRequest("/admin/departments", {
        method: "POST",
        body: JSON.stringify({ code: deptCode, name: deptName }),
      }),
    onSuccess: () => {
      setDeptCode("");
      setDeptName("");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["admin-departments"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to create department."),
  });

  const createDesig = useMutation({
    mutationFn: () =>
      apiRequest("/admin/designations", {
        method: "POST",
        body: JSON.stringify({ code: desigCode, title: desigTitle, level: 2 }),
      }),
    onSuccess: () => {
      setDesigCode("");
      setDesigTitle("");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["admin-designations"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to create designation."),
  });

  return (
    <div className="space-y-6">
      {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="flex items-center gap-2 text-base"><Building2 className="h-4 w-4" />Departments</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); createDept.mutate(); }}>
              <Input placeholder="code (e.g. motor_ops)" value={deptCode} onChange={(e) => setDeptCode(e.target.value)} />
              <Input placeholder="Department Name" value={deptName} onChange={(e) => setDeptName(e.target.value)} />
              <Button type="submit" size="sm"><Plus className="h-4 w-4" /></Button>
            </form>
            {(deptsQuery.data ?? []).map((d) => (
              <div key={d.id} className="flex justify-between rounded border p-2.5 text-xs">
                <span className="font-semibold">{d.name}</span>
                <Badge variant="outline" className="font-mono">{d.code}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Designations</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); createDesig.mutate(); }}>
              <Input placeholder="code (e.g. sr_claims)" value={desigCode} onChange={(e) => setDesigCode(e.target.value)} />
              <Input placeholder="Designation Title" value={desigTitle} onChange={(e) => setDesigTitle(e.target.value)} />
              <Button type="submit" size="sm"><Plus className="h-4 w-4" /></Button>
            </form>
            {(desigsQuery.data ?? []).map((d) => (
              <div key={d.id} className="flex justify-between rounded border p-2.5 text-xs">
                <span className="font-semibold">{d.title}</span>
                <Badge variant="secondary">Level {d.level}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 4. Visual Role & Permission Matrix
 * ------------------------------------------------------------------------- */
export function AdminRolesMatrixWorkspace() {
  const rolesQuery = useQuery({
    queryKey: ["admin-roles-matrix"],
    queryFn: () => apiRequest<RoleMatrixItem[]>("/admin/roles"),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <Lock className="h-4 w-4" />
          Role &amp; Permission Matrix
        </CardTitle>
        <CardDescription>
          Server-authoritative RBAC matrix. Super Admin permissions cannot be granted by ordinary Admins.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {(rolesQuery.data ?? []).map((r) => (
          <div key={r.role_code} className="rounded-md border p-3 text-xs space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="text-sm font-semibold">{r.role_name}</span>{" "}
                <span className="font-mono text-muted-foreground">({r.role_code})</span>
              </div>
              <div className="flex gap-2">
                {r.requires_mfa && <Badge variant="destructive">MFA Required</Badge>}
                <Badge variant="secondary">{r.assigned_users_count} users</Badge>
              </div>
            </div>
            <div className="flex flex-wrap gap-1">
              {r.permissions.map((p) => (
                <Badge key={p} variant="outline" className="font-mono text-[10px]">{p}</Badge>
              ))}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------
 * 5. Insurance Products Governance (Motor, Health, Life)
 * ------------------------------------------------------------------------- */
export function AdminProductsWorkspace() {
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [insurer, setInsurer] = useState("AutoInsure General");
  const [msg, setMsg] = useState<string | null>(null);

  const productsQuery = useQuery({
    queryKey: ["admin-products"],
    queryFn: () => apiRequest<AdminProductItem[]>("/admin/products"),
  });

  const createMotor = useMutation({
    mutationFn: () =>
      apiRequest("/admin/products/motor", {
        method: "POST",
        body: JSON.stringify({
          code,
          name,
          insurer_name: insurer,
          vehicle_category: "private_car",
          base_premium_paise: 850000,
          source_reference: "IRDAI Approved Filing",
        }),
      }),
    onSuccess: () => {
      setCode("");
      setName("");
      setMsg("Draft motor product created with version v1.0.");
      void queryClient.invalidateQueries({ queryKey: ["admin-products"] });
    },
  });

  const updateStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "pending_approval" | "published" | "archived" }) =>
      apiRequest(`/admin/products/motor/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status, reason: `Admin product workflow -> ${status}` }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin-products"] }),
  });

  return (
    <div className="space-y-6">
      {msg && <Alert><CheckCircle2 className="h-4 w-4" /><AlertDescription>{msg}</AlertDescription></Alert>}
      <Card>
        <CardHeader><CardTitle className="text-base">Create Versioned Motor Product</CardTitle></CardHeader>
        <CardContent>
          <form className="grid gap-3 sm:grid-cols-4" onSubmit={(e) => { e.preventDefault(); if (code && name) createMotor.mutate(); }}>
            <Input placeholder="Product Code (e.g. MOT-COMP-01)" value={code} onChange={(e) => setCode(e.target.value)} />
            <Input placeholder="Product Name" value={name} onChange={(e) => setName(e.target.value)} />
            <Input placeholder="Insurer Name" value={insurer} onChange={(e) => setInsurer(e.target.value)} />
            <Button type="submit" disabled={createMotor.isPending}>Create Draft</Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-base">Multi-Insurance Product Catalogue</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {(productsQuery.data ?? []).map((p) => (
            <div key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3 text-xs">
              <div>
                <p className="font-semibold">{p.name} <span className="font-mono text-muted-foreground">({p.code})</span></p>
                <p className="text-muted-foreground">{p.insurance_type.toUpperCase()} • {p.insurer_name} • Source: {p.source_reference}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={p.status === "published" ? "secondary" : "outline"}>{p.status}</Badge>
                {p.insurance_type === "motor" && p.status === "draft" && (
                  <Button size="sm" variant="outline" onClick={() => updateStatus.mutate({ id: p.id, status: "published" })}>Publish</Button>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 6. AI & Agent Operations
 * ------------------------------------------------------------------------- */
export function AdminAIOperationsWorkspace() {
  const queryClient = useQueryClient();
  const aiQuery = useQuery({
    queryKey: ["admin-ai-status"],
    queryFn: () => apiRequest<AIOperationsStatus>("/admin/ai/status"),
  });

  const mlOpsQuery = useQuery({
    queryKey: ["admin-ml-operations"],
    queryFn: () => apiRequest<AdminMLOperationsOverview>("/admin/ml/operations"),
  });

  const fraudOversightQuery = useQuery({
    queryKey: ["admin-fraud-investigations"],
    queryFn: () => apiRequest<FraudInvestigationDashboardResponse>("/admin/fraud/investigations"),
  });

  const motorAssessmentsQuery = useQuery({
    queryKey: ["admin-motor-assessments"],
    queryFn: () => apiRequest<AdminMotorAssessmentsOverview>("/admin/motor/assessments"),
  });

  const toggleAgent = useMutation({
    mutationFn: ({ code, is_active, model_name }: { code: string; is_active: boolean; model_name: string }) =>
      apiRequest(`/admin/ai/agents/${code}`, {
        method: "PUT",
        body: JSON.stringify({ is_active, model_name }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin-ai-status"] }),
  });

  const toggleModelStatus = useMutation({
    mutationFn: ({ id, deployment_status }: { id: string; deployment_status: "ACTIVE" | "DISABLED" | "RETIRED" }) =>
      apiRequest(`/admin/ml/registry/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ deployment_status }),
      }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin-ml-operations"] }),
  });

  return (
    <div className="space-y-6">
      <Alert>
        <ShieldCheck className="h-4 w-4" />
        <AlertTitle>AI Safety &amp; Governance Controls</AlertTitle>
        <AlertDescription>
          Models run with allowlisted FastAPI tools only. Zero unrestricted SQL, shell, or payment access.
        </AlertDescription>
      </Alert>

      {aiQuery.data && (
        <div className="grid gap-4 sm:grid-cols-4">
          <Card><CardHeader className="pb-2"><CardTitle className="text-xs">Provider</CardTitle></CardHeader><CardContent><p className="font-semibold uppercase">{aiQuery.data.provider}</p></CardContent></Card>
          <Card><CardHeader className="pb-2"><CardTitle className="text-xs">Copilot Runs</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{aiQuery.data.total_copilot_runs}</p></CardContent></Card>
          <Card><CardHeader className="pb-2"><CardTitle className="text-xs">Avg Latency</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{aiQuery.data.avg_latency_ms} ms</p></CardContent></Card>
          <Card><CardHeader className="pb-2"><CardTitle className="text-xs">Pending Approvals</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{aiQuery.data.pending_human_approvals}</p></CardContent></Card>
        </div>
      )}

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2 text-base"><Bot className="h-4 w-4" />Configured AI Agents</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          <Button size="sm" variant="outline" onClick={() => toggleAgent.mutate({ code: "claims_assistant", is_active: true, model_name: "qwen3.5:4b" })}>
            Initialize / Sync Claims Assistant (Qwen3.5 4B)
          </Button>
          {(aiQuery.data?.agents ?? []).map((a) => (
            <div key={a.id} className="flex items-center justify-between rounded border p-3 text-xs">
              <div>
                <p className="font-semibold">{a.name} ({a.model_name})</p>
                <p className="text-muted-foreground">Domain: {a.domain} • Prompt: {a.prompt_version}</p>
              </div>
              <Button size="sm" variant={a.is_active ? "secondary" : "outline"} onClick={() => toggleAgent.mutate({ code: a.agent_code, is_active: !a.is_active, model_name: a.model_name })}>
                {a.is_active ? "Active (Click to Pause)" : "Paused (Activate)"}
              </Button>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Motor ML Model Registry &amp; Operations</CardTitle>
          <CardDescription>
            Active model versions, validation status, inference job metrics, and deployment controls.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {mlOpsQuery.data && (
            <>
              <div className="grid gap-3 sm:grid-cols-4 text-xs">
                <div className="rounded border p-2"><p className="text-muted-foreground">Total Jobs</p><p className="text-lg font-bold">{mlOpsQuery.data.metrics.total_jobs}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Completed</p><p className="text-lg font-bold">{mlOpsQuery.data.metrics.completed_jobs}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Partial / Failed</p><p className="text-lg font-bold">{mlOpsQuery.data.metrics.partially_completed_jobs + mlOpsQuery.data.metrics.failed_jobs}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Avg Duration</p><p className="text-lg font-bold">{mlOpsQuery.data.metrics.average_duration_ms ?? 0} ms</p></div>
              </div>
              <div className="space-y-2">
                {mlOpsQuery.data.models.map((m) => (
                  <div key={m.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3 text-xs">
                    <div>
                      <p className="font-semibold">{m.model_name} ({m.model_version})</p>
                      <p className="text-muted-foreground">
                        Type: {m.model_type} • Validation: {m.validation_status}
                        {m.artifact_checksum ? ` • SHA-256: ${m.artifact_checksum.slice(0, 12)}…` : ""}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={m.deployment_status === "ACTIVE" ? "default" : "secondary"}>
                        {m.deployment_status}
                      </Badge>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={toggleModelStatus.isPending}
                        onClick={() =>
                          toggleModelStatus.mutate({
                            id: m.id,
                            deployment_status: m.deployment_status === "ACTIVE" ? "DISABLED" : "ACTIVE",
                          })
                        }
                      >
                        {m.deployment_status === "ACTIVE" ? "Disable" : "Activate"}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Fraud Investigation Oversight</CardTitle>
          <CardDescription>
            Monitor active, unassigned, escalated, and completed fraud investigations.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {fraudOversightQuery.data && (
            <>
              <div className="grid gap-3 sm:grid-cols-4">
                <div className="rounded border p-2"><p className="text-muted-foreground">Unassigned</p><p className="text-lg font-bold">{fraudOversightQuery.data.metrics.unassigned}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Under Investigation</p><p className="text-lg font-bold">{fraudOversightQuery.data.metrics.under_investigation}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Escalated</p><p className="text-lg font-bold">{fraudOversightQuery.data.metrics.escalated}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Completed</p><p className="text-lg font-bold">{fraudOversightQuery.data.metrics.completed}</p></div>
              </div>
              <div className="space-y-1">
                {fraudOversightQuery.data.investigations.slice(0, 10).map((inv) => (
                  <div key={inv.id} className="flex items-center justify-between rounded border p-2">
                    <span><strong>{inv.investigation_reference}</strong> • {inv.claim_reference} ({inv.assigned_analyst_name ?? "Unassigned"})</span>
                    <div className="flex gap-1">
                      <Badge variant="outline">{inv.risk_category}</Badge>
                      <Badge variant="secondary">{inv.investigation_status}</Badge>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Motor Claim Assessments Oversight</CardTitle>
          <CardDescription>
            Monitor Claims Officer drafts, submitted assessments, and returned revisions.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {motorAssessmentsQuery.data && (
            <>
              <div className="grid gap-3 sm:grid-cols-4">
                <div className="rounded border p-2"><p className="text-muted-foreground">Drafts</p><p className="text-lg font-bold">{motorAssessmentsQuery.data.metrics.draft}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Submitted</p><p className="text-lg font-bold">{motorAssessmentsQuery.data.metrics.submitted}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Returned</p><p className="text-lg font-bold">{motorAssessmentsQuery.data.metrics.returned}</p></div>
                <div className="rounded border p-2"><p className="text-muted-foreground">Completed</p><p className="text-lg font-bold">{motorAssessmentsQuery.data.metrics.completed}</p></div>
              </div>
              <div className="space-y-1">
                {motorAssessmentsQuery.data.assessments.slice(0, 10).map((asm) => (
                  <div key={asm.id} className="flex items-center justify-between rounded border p-2">
                    <span><strong>{asm.assessment_reference}</strong> • {asm.claim_reference} ({asm.author_name ?? "Officer"})</span>
                    <div className="flex gap-1">
                      <Badge variant="outline">{asm.assessment_outcome}</Badge>
                      <Badge variant="secondary">{asm.assessment_status}</Badge>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 7. Announcements & Settings
 * ------------------------------------------------------------------------- */
export function AdminSettingsWorkspace() {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const cfgQuery = useQuery({
    queryKey: ["admin-config-versions"],
    queryFn: () => apiRequest<ConfigVersionItem[]>("/admin/settings/versions"),
  });

  const postAnnouncement = useMutation({
    mutationFn: () =>
      apiRequest("/admin/announcements", {
        method: "POST",
        body: JSON.stringify({ title, body, audience: "all_staff", severity: "info" }),
      }),
    onSuccess: () => {
      setTitle("");
      setBody("");
      setMsg("Announcement published to staff.");
    },
  });

  return (
    <div className="space-y-6">
      {msg && <Alert><AlertDescription>{msg}</AlertDescription></Alert>}
      <Card>
        <CardHeader><CardTitle className="text-base">Publish Platform Announcement</CardTitle></CardHeader>
        <CardContent className="space-y-3">
          <Input placeholder="Announcement title..." value={title} onChange={(e) => setTitle(e.target.value)} />
          <Input placeholder="Announcement details..." value={body} onChange={(e) => setBody(e.target.value)} />
          <Button size="sm" disabled={!title || !body} onClick={() => postAnnouncement.mutate()}>Publish Announcement</Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-base">Configuration Version History</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {(cfgQuery.data ?? []).map((c) => (
            <div key={c.id} className="flex items-center justify-between rounded border p-2.5 text-xs">
              <span className="font-mono">{c.config_key} (v{c.version})</span>
              <Badge variant={c.is_active ? "secondary" : "outline"}>{c.is_active ? "Active" : "Superseded"}</Badge>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 8. Admin & Supervisor Assignment Management
 * ------------------------------------------------------------------------- */
export function AdminAssignmentsWorkspace() {
  const queryClient = useQueryClient();
  const [targetStaffId, setTargetStaffId] = useState("");
  const [reason, setReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const assignmentsQuery = useQuery({
    queryKey: ["admin-assignments-all"],
    queryFn: () =>
      apiRequest<
        {
          id: string;
          claim_id: string;
          claim_reference: string;
          assigned_staff_name: string | null;
          assignment_status: string;
          assignment_strategy: string;
          vehicle_registration: string | null;
          priority: string;
        }[]
      >("/admin/assignments"),
  });

  const workloadQuery = useQuery({
    queryKey: ["admin-staff-workload"],
    queryFn: () =>
      apiRequest<
        {
          staff_user_id: string;
          employee_code: string;
          full_name: string;
          role: string;
          insurance_scope: string;
          active_assignments: number;
          maximum_active_assignments: number;
          is_available: boolean;
        }[]
      >("/admin/staff/workload"),
  });

  const assignMutation = useMutation({
    mutationFn: ({ claimId }: { claimId: string }) =>
      apiRequest(
        `/admin/assignments/manual?claim_id=${encodeURIComponent(claimId)}&staff_user_id=${encodeURIComponent(targetStaffId)}&reason=${encodeURIComponent(reason || "Supervisor manual assignment")}`,
        { method: "POST" }
      ),
    onSuccess: () => {
      setMsg("Claim assigned successfully.");
      setErr(null);
      setReason("");
      void queryClient.invalidateQueries({ queryKey: ["admin-assignments-all"] });
      void queryClient.invalidateQueries({ queryKey: ["admin-staff-workload"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Assignment failed."),
  });

  return (
    <div className="space-y-6">
      {msg && <Alert><CheckCircle2 className="h-4 w-4" /><AlertDescription>{msg}</AlertDescription></Alert>}
      {err && <Alert variant="destructive"><AlertTriangle className="h-4 w-4" /><AlertDescription>{err}</AlertDescription></Alert>}

      <Card>
        <CardHeader><CardTitle className="text-base">Staff Workload &amp; Availability</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {(workloadQuery.data ?? []).map((w) => (
            <div key={w.staff_user_id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-2.5 text-xs">
              <div>
                <p className="font-semibold">{w.full_name} ({w.employee_code})</p>
                <p className="text-muted-foreground">{w.role} • Scope: {w.insurance_scope}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant="outline">{w.active_assignments} / {w.maximum_active_assignments} active</Badge>
                <Badge variant={w.is_available ? "secondary" : "destructive"}>{w.is_available ? "Available" : "Unavailable"}</Badge>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Claim Assignments &amp; Unassigned Queue</CardTitle>
          <CardDescription>Select an eligible staff member and reason to assign or reassign</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-2 sm:grid-cols-2">
            <select
              aria-label="Select target staff member"
              value={targetStaffId}
              onChange={(e) => setTargetStaffId(e.target.value)}
              className="h-9 rounded-md border bg-background px-3 text-xs"
            >
              <option value="">Select target staff member...</option>
              {(workloadQuery.data ?? []).map((w) => (
                <option key={w.staff_user_id} value={w.staff_user_id}>
                  {w.full_name} ({w.role}, {w.active_assignments}/{w.maximum_active_assignments})
                </option>
              ))}
            </select>
            <Input placeholder="Assignment / reassignment reason..." value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>

          {(assignmentsQuery.data ?? []).map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3 text-xs">
              <div>
                <p className="font-mono font-semibold">{a.claim_reference}</p>
                <p className="text-muted-foreground">
                  Assigned: {a.assigned_staff_name ?? "UNASSIGNED"} • Strategy: {a.assignment_strategy}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={a.assignment_status === "unassigned" ? "destructive" : "secondary"}>{a.assignment_status}</Badge>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!targetStaffId || assignMutation.isPending}
                  onClick={() => assignMutation.mutate({ claimId: a.claim_id })}
                >
                  {a.assignment_status === "unassigned" ? "Assign" : "Reassign"}
                </Button>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
