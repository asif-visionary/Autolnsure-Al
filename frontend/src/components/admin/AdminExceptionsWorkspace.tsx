import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  Play,
  Plus,
  RefreshCw,
  Search,
  ShieldAlert,
  Sliders,
  UserPlus,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { apiRequest } from "@/lib/api";

interface ExceptionMetricBucket {
  key: string;
  label: string;
  count: number;
}

interface OperationalExceptionsOverviewResponse {
  generated_at: string;
  total_exceptions: number;
  open_count: number;
  unassigned_count: number;
  in_progress_count: number;
  overdue_count: number;
  high_priority_count: number;
  escalated_count: number;
  resolved_count: number;
  closed_count: number;
  by_severity: ExceptionMetricBucket[];
  by_category: ExceptionMetricBucket[];
  by_insurance_type: ExceptionMetricBucket[];
}

interface OperationalExceptionItem {
  id: string;
  exception_reference: string;
  claim_id: string | null;
  claim_reference: string | null;
  insurance_type: string;
  exception_category: string;
  exception_code: string;
  title: string;
  description: string;
  severity: string;
  exception_status: string;
  assigned_staff_id: string | null;
  assigned_staff_name: string | null;
  assigned_department_name: string | null;
  due_at: string | null;
  is_overdue: boolean;
  detected_at: string;
  current_escalation_level: number;
  detection_rule_version: number;
  resolution_summary: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

interface OperationalExceptionListResponse {
  generated_at: string;
  total: number;
  page: number;
  page_size: number;
  items: OperationalExceptionItem[];
}

interface OperationalExceptionDetailResponse {
  exception: OperationalExceptionItem;
  assignments: {
    id: string;
    previous_staff_name: string | null;
    staff_name: string;
    assigned_by_name: string;
    assignment_type: string;
    reason: string;
    is_current: boolean;
    assigned_at: string;
  }[];
  escalations: {
    id: string;
    escalation_level: number;
    escalated_by_name: string;
    target_staff_name: string | null;
    target_role: string;
    reason: string;
    status: string;
    created_at: string;
  }[];
  events: {
    id: string;
    actor_role: string;
    action: string;
    previous_state: string | null;
    new_state: string | null;
    reason: string;
    source: string;
    occurred_at: string;
  }[];
}

interface EligibleAssigneeItem {
  staff_user_id: string;
  full_name: string;
  role: string;
  department_id: string | null;
  department_name: string | null;
  active_claim_assignments: number;
  open_exceptions: number;
}

interface ExceptionRuleItem {
  id: string;
  rule_code: string;
  name: string;
  exception_category: string;
  insurance_type: string;
  severity: string;
  threshold_minutes: number;
  escalation_delay_minutes: number;
  is_enabled: boolean;
  rule_version: number;
  description: string;
  updated_at: string;
}

function formatDate(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? v : d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function severityVariant(sev: string): "destructive" | "secondary" | "default" | "outline" {
  if (sev === "critical" || sev === "high") return "destructive";
  if (sev === "medium") return "secondary";
  return "outline";
}

export function AdminExceptionsWorkspace({ globalSearch = "" }: { globalSearch?: string }) {
  const qc = useQueryClient();
  const [activeTab, setActiveTab] = useState("overview");
  const [search, setSearch] = useState(globalSearch);
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [severityFilter, setSeverityFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [unassignedOnly, setUnassignedOnly] = useState(false);
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [page, setPage] = useState(1);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [assigneeId, setAssigneeId] = useState("");
  const [assignReason, setAssignReason] = useState("");
  const [escLevel, setEscLevel] = useState("1");
  const [escRole, setEscRole] = useState("operations_supervisor");
  const [escReason, setEscReason] = useState("");
  const [resSummary, setResSummary] = useState("");
  const [reopenReason, setReopenReason] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newCategory, setNewCategory] = useState("workflow_delay");
  const [newSeverity, setNewSeverity] = useState("medium");
  const [newClaimRef, setNewClaimRef] = useState("");

  useEffect(() => {
    setSearch(globalSearch);
    setPage(1);
  }, [globalSearch]);

  const listParams = useMemo(() => {
    const qs = new URLSearchParams();
    if (search.trim()) qs.set("search", search.trim());
    if (categoryFilter !== "all") qs.set("exception_category", categoryFilter);
    if (severityFilter !== "all") qs.set("severity", severityFilter);
    if (statusFilter !== "all") qs.set("exception_status", statusFilter);
    if (unassignedOnly) qs.set("unassigned_only", "true");
    if (overdueOnly) qs.set("overdue_only", "true");
    qs.set("page", String(page));
    qs.set("page_size", "20");
    return qs.toString();
  }, [search, categoryFilter, severityFilter, statusFilter, unassignedOnly, overdueOnly, page]);

  const overviewQuery = useQuery({
    queryKey: ["admin-exceptions-overview"],
    queryFn: () => apiRequest<OperationalExceptionsOverviewResponse>("/admin/exceptions/overview"),
    refetchInterval: 20_000,
  });

  const listQuery = useQuery({
    queryKey: ["admin-exceptions-list", listParams],
    queryFn: () => apiRequest<OperationalExceptionListResponse>(`/admin/exceptions?${listParams}`),
    refetchInterval: 20_000,
  });

  const detailQuery = useQuery({
    queryKey: ["admin-exception-detail", selectedId],
    queryFn: () => apiRequest<OperationalExceptionDetailResponse>(`/admin/exceptions/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const assigneesQuery = useQuery({
    queryKey: ["admin-exception-assignees"],
    queryFn: () => apiRequest<EligibleAssigneeItem[]>("/admin/exceptions/eligible-assignees"),
  });

  const rulesQuery = useQuery({
    queryKey: ["admin-exception-rules"],
    queryFn: () => apiRequest<ExceptionRuleItem[]>("/admin/exceptions/rules"),
  });

  const invalidateAll = () => {
    void qc.invalidateQueries({ queryKey: ["admin-exceptions-overview"] });
    void qc.invalidateQueries({ queryKey: ["admin-exceptions-list"] });
    void qc.invalidateQueries({ queryKey: ["admin-exception-detail"] });
    void qc.invalidateQueries({ queryKey: ["admin-exception-assignees"] });
    void qc.invalidateQueries({ queryKey: ["admin-exception-rules"] });
  };

  const detectMutation = useMutation({
    mutationFn: () => apiRequest("/admin/exceptions/detect", { method: "POST" }),
    onSuccess: () => invalidateAll(),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest("/admin/exceptions", {
        method: "POST",
        body: JSON.stringify({
          claim_reference: newClaimRef.trim() || null,
          insurance_type: "motor",
          exception_category: newCategory,
          exception_code: `MANUAL_${newCategory.toUpperCase()}`,
          title: newTitle.trim(),
          severity: newSeverity,
        }),
      }),
    onSuccess: () => {
      setCreateOpen(false);
      setNewTitle("");
      setNewClaimRef("");
      invalidateAll();
    },
  });

  const assignMutation = useMutation({
    mutationFn: (opts: { isReassign: boolean; expectedVersion: number }) =>
      apiRequest(`/admin/exceptions/${selectedId}/${opts.isReassign ? "reassign" : "assign"}`, {
        method: "POST",
        body: JSON.stringify({
          staff_user_id: assigneeId,
          reason: assignReason.trim(),
          expected_version: opts.expectedVersion,
        }),
      }),
    onSuccess: () => {
      setActionError(null);
      setAssignReason("");
      invalidateAll();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Assignment failed"),
  });

  const escalateMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/exceptions/${selectedId}/escalate`, {
        method: "POST",
        body: JSON.stringify({
          escalation_level: Number(escLevel),
          target_role: escRole,
          reason: escReason.trim(),
        }),
      }),
    onSuccess: () => {
      setActionError(null);
      setEscReason("");
      invalidateAll();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Escalation failed"),
  });

  const resolveMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/exceptions/${selectedId}/resolve`, {
        method: "POST",
        body: JSON.stringify({ resolution_summary: resSummary.trim() }),
      }),
    onSuccess: () => {
      setActionError(null);
      setResSummary("");
      invalidateAll();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Resolution failed"),
  });

  const closeMutation = useMutation({
    mutationFn: () => apiRequest(`/admin/exceptions/${selectedId}/close`, { method: "POST" }),
    onSuccess: () => {
      setActionError(null);
      invalidateAll();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Close failed"),
  });

  const reopenMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/admin/exceptions/${selectedId}/reopen`, {
        method: "POST",
        body: JSON.stringify({ reason: reopenReason.trim() }),
      }),
    onSuccess: () => {
      setActionError(null);
      setReopenReason("");
      invalidateAll();
    },
    onError: (err) => setActionError(err instanceof Error ? err.message : "Reopen failed"),
  });

  const toggleRuleMutation = useMutation({
    mutationFn: (rule: ExceptionRuleItem) =>
      apiRequest(`/admin/exceptions/rules/${rule.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_enabled: !rule.is_enabled }),
      }),
    onSuccess: () => invalidateAll(),
  });

  const ov = overviewQuery.data;
  const listData = listQuery.data;
  const detail = detailQuery.data;

  const drillToQueue = (opts: { status?: string; severity?: string; unassigned?: boolean; overdue?: boolean }) => {
    setStatusFilter(opts.status ?? "all");
    setSeverityFilter(opts.severity ?? "all");
    setUnassignedOnly(Boolean(opts.unassigned));
    setOverdueOnly(Boolean(opts.overdue));
    setPage(1);
    setActiveTab("exceptions");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Operational Exceptions &amp; Escalation</h2>
          <p className="text-sm text-muted-foreground">
            Monitor stalled claims, unassigned queues, document/AI failures, SLA rules, and audit trails.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => invalidateAll()}
            disabled={overviewQuery.isFetching || listQuery.isFetching}
          >
            <RefreshCw className={`mr-1.5 h-4 w-4 ${overviewQuery.isFetching ? "animate-spin" : ""}`} />
            Refresh
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => detectMutation.mutate()}
            disabled={detectMutation.isPending}
          >
            <Play className="mr-1.5 h-4 w-4" />
            {detectMutation.isPending ? "Scanning..." : "Run Detection"}
          </Button>
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <Plus className="mr-1.5 h-4 w-4" />
            Log Exception
          </Button>
        </div>
      </div>

      {overviewQuery.isError && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Exceptions Data Unavailable</AlertTitle>
          <AlertDescription>Unable to load operational exceptions right now.</AlertDescription>
        </Alert>
      )}

      {/* 8 Summary Cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({})}>
          <CardHeader className="pb-1">
            <CardDescription>Total Exceptions</CardDescription>
            <CardTitle className="text-2xl">{ov?.total_exceptions ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({ status: "OPEN" })}>
          <CardHeader className="pb-1">
            <CardDescription>Open</CardDescription>
            <CardTitle className="text-2xl">{ov?.open_count ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({ unassigned: true })}>
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between">
              <span>Unassigned</span>
              <UserPlus className="h-4 w-4 text-amber-500" />
            </CardDescription>
            <CardTitle className="text-2xl">{ov?.unassigned_count ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({ status: "IN_PROGRESS" })}>
          <CardHeader className="pb-1">
            <CardDescription>In Progress</CardDescription>
            <CardTitle className="text-2xl">{ov?.in_progress_count ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({ overdue: true })}>
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between">
              <span>Overdue</span>
              <Clock className="h-4 w-4 text-destructive" />
            </CardDescription>
            <CardTitle className="text-2xl">{ov?.overdue_count ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({ severity: "high" })}>
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between">
              <span>High Priority</span>
              <ShieldAlert className="h-4 w-4 text-destructive" />
            </CardDescription>
            <CardTitle className="text-2xl">{ov?.high_priority_count ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({ status: "ESCALATED" })}>
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between">
              <span>Escalated</span>
              <ArrowUpRight className="h-4 w-4 text-amber-600" />
            </CardDescription>
            <CardTitle className="text-2xl">{ov?.escalated_count ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
        <Card className="cursor-pointer hover:border-primary/50" onClick={() => drillToQueue({ status: "RESOLVED" })}>
          <CardHeader className="pb-1">
            <CardDescription className="flex items-center justify-between">
              <span>Resolved</span>
              <CheckCircle2 className="h-4 w-4 text-emerald-500" />
            </CardDescription>
            <CardTitle className="text-2xl">{ov?.resolved_count ?? "—"}</CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="overview">Overview &amp; Distributions</TabsTrigger>
          <TabsTrigger value="exceptions">All Exceptions ({listData?.total ?? ov?.total_exceptions ?? 0})</TabsTrigger>
          <TabsTrigger value="rules">SLA &amp; Detection Rules</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="space-y-4 pt-3">
          <div className="grid gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">By Severity</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {(ov?.by_severity ?? []).map((b) => (
                  <div key={b.key} className="flex items-center justify-between">
                    <span>{b.label}</span>
                    <Badge variant={severityVariant(b.key)}>{b.count}</Badge>
                  </div>
                ))}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-base">By Category</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {(ov?.by_category ?? []).length === 0 ? (
                  <p className="text-muted-foreground">No exceptions detected yet.</p>
                ) : (
                  (ov?.by_category ?? []).map((b) => (
                    <div key={b.key} className="flex items-center justify-between">
                      <span>{b.label}</span>
                      <Badge variant="outline">{b.count}</Badge>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-base">By Insurance Line</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {(ov?.by_insurance_type ?? []).map((b) => (
                  <div key={b.key} className="flex items-center justify-between">
                    <span>{b.label}</span>
                    <Badge variant="outline">{b.count}</Badge>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="exceptions" className="space-y-4 pt-3">
          <Card>
            <CardContent className="pt-5">
              <div className="grid gap-3 md:grid-cols-5">
                <div className="relative md:col-span-2">
                  <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    aria-label="Search operational exceptions"
                    placeholder="Search ref, claim, title, assignee..."
                    className="pl-8"
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                  />
                </div>
                <Select value={categoryFilter} onValueChange={setCategoryFilter}>
                  <SelectTrigger aria-label="Exception category">
                    <SelectValue placeholder="Category" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Categories</SelectItem>
                    <SelectItem value="assignment">Assignment</SelectItem>
                    <SelectItem value="workflow_delay">Workflow Delay</SelectItem>
                    <SelectItem value="document">Document</SelectItem>
                    <SelectItem value="ai_processing">AI Processing</SelectItem>
                    <SelectItem value="customer_action">Customer Action</SelectItem>
                    <SelectItem value="staff_operational">Staff / Operational</SelectItem>
                    <SelectItem value="integration_system">Integration / System</SelectItem>
                  </SelectContent>
                </Select>
                <Select value={severityFilter} onValueChange={setSeverityFilter}>
                  <SelectTrigger aria-label="Exception severity">
                    <SelectValue placeholder="Severity" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Severities</SelectItem>
                    <SelectItem value="critical">Critical</SelectItem>
                    <SelectItem value="high">High</SelectItem>
                    <SelectItem value="medium">Medium</SelectItem>
                    <SelectItem value="low">Low</SelectItem>
                  </SelectContent>
                </Select>
                <Select value={statusFilter} onValueChange={setStatusFilter}>
                  <SelectTrigger aria-label="Exception status">
                    <SelectValue placeholder="Status" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Statuses</SelectItem>
                    <SelectItem value="OPEN">OPEN</SelectItem>
                    <SelectItem value="ASSIGNED">ASSIGNED</SelectItem>
                    <SelectItem value="ACKNOWLEDGED">ACKNOWLEDGED</SelectItem>
                    <SelectItem value="IN_PROGRESS">IN_PROGRESS</SelectItem>
                    <SelectItem value="ESCALATED">ESCALATED</SelectItem>
                    <SelectItem value="RESOLVED">RESOLVED</SelectItem>
                    <SelectItem value="CLOSED">CLOSED</SelectItem>
                    <SelectItem value="REOPENED">REOPENED</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="pt-5">
              {listQuery.isLoading ? (
                <p className="py-8 text-center text-sm text-muted-foreground">Loading exceptions...</p>
              ) : !listData || listData.items.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">No operational exceptions match your filters.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b text-left text-xs text-muted-foreground">
                        <th className="py-2 pr-3 font-medium">Exception Ref</th>
                        <th className="py-2 pr-3 font-medium">Claim Ref</th>
                        <th className="py-2 pr-3 font-medium">Category</th>
                        <th className="py-2 pr-3 font-medium">Severity</th>
                        <th className="py-2 pr-3 font-medium">Status</th>
                        <th className="py-2 pr-3 font-medium">Assigned Staff</th>
                        <th className="py-2 pr-3 font-medium">Escalation</th>
                        <th className="py-2 text-right font-medium">Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {listData.items.map((item) => (
                        <tr key={item.id} className="border-b last:border-0">
                          <td className="py-2.5 pr-3 font-mono text-xs font-medium">{item.exception_reference}</td>
                          <td className="py-2.5 pr-3 font-mono text-xs">{item.claim_reference ?? "System"}</td>
                          <td className="py-2.5 pr-3 text-xs">{item.exception_category}</td>
                          <td className="py-2.5 pr-3">
                            <Badge variant={severityVariant(item.severity)}>{item.severity}</Badge>
                          </td>
                          <td className="py-2.5 pr-3">
                            <Badge variant="outline">{item.exception_status}</Badge>
                          </td>
                          <td className="py-2.5 pr-3 text-xs">{item.assigned_staff_name ?? "Unassigned"}</td>
                          <td className="py-2.5 pr-3 text-xs">L{item.current_escalation_level}</td>
                          <td className="py-2.5 text-right">
                            <Button size="sm" variant="outline" onClick={() => setSelectedId(item.id)}>
                              Manage
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="rules" className="pt-3">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Sliders className="h-4 w-4" />
                Versioned SLA &amp; Detection Rules
              </CardTitle>
              <CardDescription>
                Enable or disable detection rules; threshold changes increment the rule version and are audited.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-xs text-muted-foreground">
                      <th className="py-2 pr-3 font-medium">Code</th>
                      <th className="py-2 pr-3 font-medium">Name</th>
                      <th className="py-2 pr-3 font-medium">Severity</th>
                      <th className="py-2 pr-3 font-medium">Threshold (min)</th>
                      <th className="py-2 pr-3 font-medium">Version</th>
                      <th className="py-2 text-right font-medium">State</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(rulesQuery.data ?? []).map((rule) => (
                      <tr key={rule.id} className="border-b last:border-0">
                        <td className="py-2.5 pr-3 font-mono text-xs">{rule.rule_code}</td>
                        <td className="py-2.5 pr-3">{rule.name}</td>
                        <td className="py-2.5 pr-3">
                          <Badge variant={severityVariant(rule.severity)}>{rule.severity}</Badge>
                        </td>
                        <td className="py-2.5 pr-3">{rule.threshold_minutes}</td>
                        <td className="py-2.5 pr-3 font-mono text-xs">v{rule.rule_version}</td>
                        <td className="py-2.5 text-right">
                          <Button
                            size="sm"
                            variant={rule.is_enabled ? "default" : "outline"}
                            onClick={() => toggleRuleMutation.mutate(rule)}
                          >
                            {rule.is_enabled ? "Enabled" : "Disabled"}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {/* Manual Create Modal */}
      {createOpen && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md">
            <CardHeader>
              <CardTitle className="text-base">Log Manual Operational Exception</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <Input
                placeholder="Exception title"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
              />
              <Input
                placeholder="Claim reference (optional)"
                value={newClaimRef}
                onChange={(e) => setNewClaimRef(e.target.value)}
              />
              <Select value={newCategory} onValueChange={setNewCategory}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="assignment">Assignment</SelectItem>
                  <SelectItem value="workflow_delay">Workflow Delay</SelectItem>
                  <SelectItem value="document">Document</SelectItem>
                  <SelectItem value="ai_processing">AI Processing</SelectItem>
                  <SelectItem value="integration_system">Integration / System</SelectItem>
                </SelectContent>
              </Select>
              <Select value={newSeverity} onValueChange={setNewSeverity}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="critical">Critical</SelectItem>
                  <SelectItem value="high">High</SelectItem>
                  <SelectItem value="medium">Medium</SelectItem>
                  <SelectItem value="low">Low</SelectItem>
                </SelectContent>
              </Select>
              <div className="flex justify-end gap-2 pt-2">
                <Button variant="ghost" onClick={() => setCreateOpen(false)}>Cancel</Button>
                <Button
                  disabled={newTitle.trim().length < 3 || createMutation.isPending}
                  onClick={() => createMutation.mutate()}
                >
                  Create
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Detail & Actions Modal */}
      {selectedId && (
        <div role="dialog" aria-modal="true" className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/50 p-4">
          <Card className="my-8 max-h-[90vh] w-full max-w-2xl overflow-y-auto">
            <CardHeader className="flex flex-row items-start justify-between gap-4">
              <div>
                <CardTitle className="text-base">
                  {detail?.exception.exception_reference ?? "Loading..."} — {detail?.exception.title}
                </CardTitle>
                <CardDescription>
                  Status: {detail?.exception.exception_status} · Severity: {detail?.exception.severity} · Rule v
                  {detail?.exception.detection_rule_version}
                </CardDescription>
              </div>
              <Button size="sm" variant="ghost" onClick={() => setSelectedId(null)}>
                Close
              </Button>
            </CardHeader>
            <CardContent className="space-y-5 text-sm">
              {actionError && (
                <Alert variant="destructive">
                  <AlertTriangle className="h-4 w-4" />
                  <AlertDescription>{actionError}</AlertDescription>
                </Alert>
              )}

              {detail && (
                <>
                  <p className="text-xs text-muted-foreground">{detail.exception.description}</p>

                  {/* Assign / Reassign */}
                  <div className="space-y-2 rounded-md border p-3">
                    <p className="text-xs font-semibold">
                      {detail.exception.assigned_staff_id ? "Reassign Exception" : "Assign Exception"}
                    </p>
                    <select
                      aria-label="Select eligible staff"
                      className="h-9 w-full rounded-md border bg-background px-2 text-xs"
                      value={assigneeId}
                      onChange={(e) => setAssigneeId(e.target.value)}
                    >
                      <option value="">Select eligible staff member...</option>
                      {(assigneesQuery.data ?? []).map((a) => (
                        <option key={a.staff_user_id} value={a.staff_user_id}>
                          {a.full_name} ({a.role} · Active: {a.active_claim_assignments} claims, {a.open_exceptions} exceptions)
                        </option>
                      ))}
                    </select>
                    <Input
                      placeholder="Assignment reason..."
                      value={assignReason}
                      onChange={(e) => setAssignReason(e.target.value)}
                    />
                    <Button
                      size="sm"
                      disabled={!assigneeId || assignReason.trim().length < 3 || assignMutation.isPending}
                      onClick={() =>
                        assignMutation.mutate({
                          isReassign: Boolean(detail.exception.assigned_staff_id),
                          expectedVersion: detail.exception.version,
                        })
                      }
                    >
                      {detail.exception.assigned_staff_id ? "Reassign Staff" : "Assign Staff"}
                    </Button>
                  </div>

                  {/* Escalate */}
                  {detail.exception.exception_status !== "RESOLVED" &&
                    detail.exception.exception_status !== "CLOSED" && (
                      <div className="space-y-2 rounded-md border p-3">
                        <p className="text-xs font-semibold">Escalate Exception</p>
                        <div className="grid grid-cols-2 gap-2">
                          <Select value={escLevel} onValueChange={setEscLevel}>
                            <SelectTrigger><SelectValue /></SelectTrigger>
                            <SelectContent>
                              <SelectItem value="1">Level 1 — Supervisor</SelectItem>
                              <SelectItem value="2">Level 2 — Ops Supervisor</SelectItem>
                              <SelectItem value="3">Level 3 — Admin Authority</SelectItem>
                            </SelectContent>
                          </Select>
                          <Select value={escRole} onValueChange={setEscRole}>
                            <SelectTrigger><SelectValue /></SelectTrigger>
                            <SelectContent>
                              <SelectItem value="operations_supervisor">Operations Supervisor</SelectItem>
                              <SelectItem value="admin">Administrator</SelectItem>
                            </SelectContent>
                          </Select>
                        </div>
                        <Input
                          placeholder="Escalation reason..."
                          value={escReason}
                          onChange={(e) => setEscReason(e.target.value)}
                        />
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={escReason.trim().length < 5 || escalateMutation.isPending}
                          onClick={() => escalateMutation.mutate()}
                        >
                          Escalate
                        </Button>
                      </div>
                    )}

                  {/* Resolve / Close / Reopen */}
                  <div className="space-y-2 rounded-md border p-3">
                    <p className="text-xs font-semibold">Resolution &amp; Closure</p>
                    {detail.exception.exception_status !== "RESOLVED" &&
                      detail.exception.exception_status !== "CLOSED" && (
                        <div className="flex gap-2">
                          <Input
                            placeholder="Resolution summary..."
                            value={resSummary}
                            onChange={(e) => setResSummary(e.target.value)}
                          />
                          <Button
                            size="sm"
                            disabled={resSummary.trim().length < 5 || resolveMutation.isPending}
                            onClick={() => resolveMutation.mutate()}
                          >
                            Resolve
                          </Button>
                        </div>
                      )}
                    {detail.exception.exception_status === "RESOLVED" && (
                      <Button size="sm" onClick={() => closeMutation.mutate()}>
                        Formally Close Exception
                      </Button>
                    )}
                    {(detail.exception.exception_status === "RESOLVED" ||
                      detail.exception.exception_status === "CLOSED") && (
                      <div className="flex gap-2">
                        <Input
                          placeholder="Reason to reopen..."
                          value={reopenReason}
                          onChange={(e) => setReopenReason(e.target.value)}
                        />
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={reopenReason.trim().length < 5 || reopenMutation.isPending}
                          onClick={() => reopenMutation.mutate()}
                        >
                          Reopen
                        </Button>
                      </div>
                    )}
                  </div>

                  {/* Audit Timeline */}
                  <div>
                    <p className="mb-2 text-xs font-semibold">Audit Timeline ({detail.events.length})</p>
                    <div className="space-y-1.5 text-xs">
                      {detail.events.map((ev) => (
                        <div key={ev.id} className="rounded border p-2">
                          <div className="flex justify-between font-medium">
                            <span className="font-mono">{ev.action}</span>
                            <span className="text-muted-foreground">{formatDate(ev.occurred_at)}</span>
                          </div>
                          <p className="text-muted-foreground">
                            {ev.previous_state ?? "—"} → {ev.new_state ?? "—"} · Actor: {ev.actor_role}
                          </p>
                          {ev.reason && <p className="mt-0.5">{ev.reason}</p>}
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
