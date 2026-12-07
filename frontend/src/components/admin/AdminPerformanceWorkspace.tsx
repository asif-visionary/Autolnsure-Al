import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Gauge,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sliders,
  StopCircle,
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

interface DurationStats {
  sample_count: number;
  avg_seconds: number | null;
  median_seconds: number | null;
  p90_seconds: number | null;
  p95_seconds: number | null;
  min_seconds: number | null;
  max_seconds: number | null;
  availability_note: string | null;
}

interface InsuranceModuleSummary {
  insurance_type: string;
  total_claims: number;
  completed_claims: number;
  pending_claims: number;
  overall_processing_stats: DurationStats;
  pending_age_stats: DurationStats;
  sla_evaluated_count: number;
  sla_compliant_count: number;
  sla_breached_count: number;
  sla_no_policy_count: number;
  sla_compliance_pct: number | null;
}

interface PerformanceOverviewResponse {
  generated_at: string;
  clock_type_note: string;
  insurance_type_filter: string;
  total_claims: number;
  completed_claims: number;
  pending_claims: number;
  overall_processing_stats: DurationStats;
  pending_age_stats: DurationStats;
  sla_evaluated_count: number;
  sla_compliant_count: number;
  sla_breached_count: number;
  sla_at_risk_count: number;
  sla_paused_count: number;
  sla_no_policy_count: number;
  sla_compliance_pct: number | null;
  active_bottlenecks_count: number;
  modules: InsuranceModuleSummary[];
}

interface StagePerformanceItem {
  stage_key: string;
  stage_label: string;
  insurance_type: string;
  stats: DurationStats;
  backlog_count: number;
  sla_evaluated_count: number;
  sla_compliant_count: number;
  sla_breached_count: number;
  sla_no_policy_count: number;
  sla_compliance_pct: number | null;
  clock_type_note: string;
}

interface SLAMeasurementItem {
  id: string;
  policy_id: string | null;
  policy_version: number;
  target_minutes_snapshot: number;
  warning_threshold_minutes_snapshot: number;
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  sla_category: string;
  clock_status: string;
  started_at: string | null;
  paused_at: string | null;
  accumulated_pause_seconds: number;
  stopped_at: string | null;
  due_at: string | null;
  elapsed_seconds: number;
  is_breached: boolean;
  breached_at: string | null;
  department_id: string | null;
  assigned_staff_id: string | null;
  attempt_number: number;
}

interface SLASummaryResponse {
  generated_at: string;
  total_measurements: number;
  evaluated_for_compliance: number;
  compliant_count: number;
  breached_count: number;
  at_risk_count: number;
  paused_count: number;
  running_count: number;
  compliance_pct: number | null;
  denominator_note: string;
  measurements: SLAMeasurementItem[];
}

interface SLAClockEventItem {
  id: string;
  event_type: string;
  reason: string;
  actor_user_id: string | null;
  occurred_at: string;
}

interface SLAMeasurementDetailResponse {
  measurement: SLAMeasurementItem;
  events: SLAClockEventItem[];
}

interface DepartmentPerformanceItem {
  department_id: string | null;
  department_name: string;
  staff_count: number;
  active_assignments: number;
  completed_assignments: number;
  turnaround_stats: DurationStats;
  sla_evaluated_count: number;
  sla_breached_count: number;
  sla_compliance_pct: number | null;
}

interface StaffWorkloadAnalyticsItem {
  staff_user_id: string;
  full_name: string;
  role: string;
  department_name: string | null;
  availability_status: string;
  active_assignments: number;
  maximum_active_assignments: number;
  utilization_pct: number | null;
  completed_assignments: number;
  avg_acknowledgement_seconds: number | null;
  avg_turnaround_seconds: number | null;
  breached_sla_count: number;
}

interface OperationalBottleneckItem {
  id: string;
  bottleneck_reference: string;
  workflow_stage: string;
  department_id: string | null;
  department_name: string | null;
  insurance_type: string;
  affected_count: number;
  median_wait_seconds: number;
  p90_wait_seconds: number;
  breach_rate_pct: number;
  rule_version: string;
  recommendation: string;
  status: string;
  detected_at: string;
}

interface SLAPolicyItem {
  id: string;
  policy_code: string;
  name: string;
  sla_category: string;
  insurance_type: string;
  workflow_stage: string;
  target_minutes: number;
  warning_threshold_minutes: number;
  clock_type: string;
  start_event: string;
  stop_event: string;
  policy_version: number;
  is_active: boolean;
  effective_from: string;
}

function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "Unavailable";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${(seconds / 60).toFixed(1)}m`;
  if (seconds < 86400) return `${(seconds / 3600).toFixed(1)}h`;
  return `${(seconds / 86400).toFixed(1)}d`;
}

function formatPct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "Unavailable";
  return `${value.toFixed(1)}%`;
}

export function AdminPerformanceWorkspace({ globalSearch = "" }: { globalSearch?: string }) {
  const queryClient = useQueryClient();
  const [insuranceType, setInsuranceType] = useState<string>("all");
  const [clockStatusFilter, setClockStatusFilter] = useState<string>("all");
  const [selectedMeasurementId, setSelectedMeasurementId] = useState<string | null>(null);
  const [actionReason, setActionReason] = useState<string>("Admin operational review");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Policy creation state
  const [policyCode, setPolicyCode] = useState("MOTOR-OVERALL-48H");
  const [policyName, setPolicyName] = useState("Motor Overall Processing 48h");
  const [slaCategory, setSlaCategory] = useState("overall_claim_processing");
  const [policyInsType, setPolicyInsType] = useState("motor");
  const [targetMinutes, setTargetMinutes] = useState("2880");
  const [warningMinutes, setWarningMinutes] = useState("2160");

  const overviewQuery = useQuery<PerformanceOverviewResponse>({
    queryKey: ["admin-performance-overview", insuranceType],
    queryFn: () =>
      apiRequest<PerformanceOverviewResponse>(
        `/admin/performance/overview?insurance_type=${insuranceType}`
      ),
  });

  const stagesQuery = useQuery<StagePerformanceItem[]>({
    queryKey: ["admin-performance-stages", insuranceType],
    queryFn: () =>
      apiRequest<StagePerformanceItem[]>(
        `/admin/performance/stages?insurance_type=${insuranceType}`
      ),
  });

  const slaSummaryQuery = useQuery<SLASummaryResponse>({
    queryKey: ["admin-performance-sla-summary", insuranceType, clockStatusFilter],
    queryFn: () => {
      const params = new URLSearchParams({ insurance_type: insuranceType });
      if (clockStatusFilter !== "all") params.set("clock_status", clockStatusFilter);
      return apiRequest<SLASummaryResponse>(
        `/admin/performance/sla-summary?${params.toString()}`
      );
    },
  });

  const departmentsQuery = useQuery<DepartmentPerformanceItem[]>({
    queryKey: ["admin-performance-departments"],
    queryFn: () =>
      apiRequest<DepartmentPerformanceItem[]>("/admin/performance/departments"),
  });

  const staffWorkloadQuery = useQuery<StaffWorkloadAnalyticsItem[]>({
    queryKey: ["admin-performance-staff-workload"],
    queryFn: () =>
      apiRequest<StaffWorkloadAnalyticsItem[]>("/admin/performance/staff-workload"),
  });

  const bottlenecksQuery = useQuery<OperationalBottleneckItem[]>({
    queryKey: ["admin-performance-bottlenecks"],
    queryFn: () =>
      apiRequest<OperationalBottleneckItem[]>("/admin/performance/bottlenecks"),
  });

  const policiesQuery = useQuery<SLAPolicyItem[]>({
    queryKey: ["admin-sla-policies"],
    queryFn: () => apiRequest<SLAPolicyItem[]>("/admin/sla-policies"),
  });

  const measurementDetailQuery = useQuery<SLAMeasurementDetailResponse>({
    queryKey: ["admin-sla-measurement-detail", selectedMeasurementId],
    enabled: Boolean(selectedMeasurementId),
    queryFn: () =>
      apiRequest<SLAMeasurementDetailResponse>(
        `/admin/performance/sla/${selectedMeasurementId}`
      ),
  });

  const refreshAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["admin-performance-overview"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-performance-stages"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-performance-sla-summary"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-performance-departments"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-performance-staff-workload"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-performance-bottlenecks"] });
    void queryClient.invalidateQueries({ queryKey: ["admin-sla-policies"] });
  };

  const evaluateMutation = useMutation({
    mutationFn: () =>
      apiRequest<{
        policies_evaluated: number;
        measurements_created: number;
        measurements_updated: number;
        breaches_detected: number;
        exceptions_created: number;
      }>("/admin/performance/evaluate", { method: "POST" }),
    onSuccess: (res) => {
      setStatusMessage(
        `Evaluated ${res.policies_evaluated} policies: ${res.measurements_created} created, ${res.measurements_updated} updated, ${res.breaches_detected} breaches, ${res.exceptions_created} exceptions.`
      );
      refreshAll();
    },
  });

  const detectBottlenecksMutation = useMutation({
    mutationFn: () =>
      apiRequest<OperationalBottleneckItem[]>("/admin/performance/bottlenecks/detect", {
        method: "POST",
        body: JSON.stringify({ min_sample_size: 3, breach_rate_threshold_pct: 20 }),
      }),
    onSuccess: (res) => {
      setStatusMessage(`Bottleneck scan completed: ${res.length} bottleneck records evaluated.`);
      refreshAll();
    },
  });

  const clockActionMutation = useMutation({
    mutationFn: ({
      measurementId,
      action,
      reason,
    }: {
      measurementId: string;
      action: "pause" | "resume" | "stop" | "reopen";
      reason: string;
    }) =>
      apiRequest<SLAMeasurementDetailResponse>(
        `/admin/performance/sla/${measurementId}/${action}`,
        { method: "POST", body: JSON.stringify({ reason }) }
      ),
    onSuccess: () => {
      setStatusMessage("SLA clock state updated.");
      refreshAll();
      void queryClient.invalidateQueries({ queryKey: ["admin-sla-measurement-detail"] });
    },
  });

  const createPolicyMutation = useMutation({
    mutationFn: () =>
      apiRequest<SLAPolicyItem>("/admin/sla-policies", {
        method: "POST",
        body: JSON.stringify({
          policy_code: policyCode.trim(),
          name: policyName.trim(),
          sla_category: slaCategory,
          insurance_type: policyInsType,
          workflow_stage: slaCategory,
          target_minutes: Number(targetMinutes),
          warning_threshold_minutes: Number(warningMinutes),
          clock_type: "calendar",
          start_event: "claim_submitted",
          stop_event: "claim_completed",
          pause_conditions: ["documents_pending", "awaiting_customer_info"],
        }),
      }),
    onSuccess: (pol) => {
      setStatusMessage(`Created SLA policy ${pol.policy_code} (v${pol.policy_version}).`);
      refreshAll();
    },
  });

  const filteredMeasurements = useMemo(() => {
    const rows = slaSummaryQuery.data?.measurements ?? [];
    const q = globalSearch.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (r) =>
        r.claim_reference.toLowerCase().includes(q) ||
        r.sla_category.toLowerCase().includes(q) ||
        r.insurance_type.toLowerCase().includes(q)
    );
  }, [slaSummaryQuery.data?.measurements, globalSearch]);

  const overview = overviewQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            SLA Monitoring & Operational Performance Analytics
          </h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            {overview
              ? `${overview.clock_type_note} • Last refreshed ${new Date(overview.generated_at).toLocaleString()}`
              : "Measuring stage turnaround times, SLA compliance, and bottlenecks across Motor, Health, and Life."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select value={insuranceType} onValueChange={setInsuranceType}>
            <SelectTrigger className="w-36" aria-label="Insurance Module Filter">
              <SelectValue placeholder="Module" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Modules</SelectItem>
              <SelectItem value="motor">Motor</SelectItem>
              <SelectItem value="health">Health</SelectItem>
              <SelectItem value="life">Life</SelectItem>
            </SelectContent>
          </Select>

          <Button
            variant="outline"
            size="sm"
            onClick={() => evaluateMutation.mutate()}
            disabled={evaluateMutation.isPending}
          >
            <RefreshCw className="mr-1.5 h-4 w-4" />
            {evaluateMutation.isPending ? "Evaluating..." : "Evaluate SLA Clocks"}
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={() => detectBottlenecksMutation.mutate()}
            disabled={detectBottlenecksMutation.isPending}
          >
            <Gauge className="mr-1.5 h-4 w-4" />
            {detectBottlenecksMutation.isPending ? "Scanning..." : "Detect Bottlenecks"}
          </Button>
        </div>
      </div>

      {statusMessage && (
        <Alert>
          <CheckCircle2 className="h-4 w-4" />
          <AlertTitle>Operation Completed</AlertTitle>
          <AlertDescription>{statusMessage}</AlertDescription>
        </Alert>
      )}

      {overviewQuery.isError && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Unable to load performance metrics</AlertTitle>
          <AlertDescription>
            {overviewQuery.error instanceof Error
              ? overviewQuery.error.message
              : "Unexpected error fetching SLA overview."}
          </AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">SLA Compliance</CardTitle>
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview ? formatPct(overview.sla_compliance_pct) : "..."}
            </div>
            <p className="text-xs text-slate-500">
              {overview
                ? `${overview.sla_compliant_count}/${overview.sla_evaluated_count} evaluated (${overview.sla_no_policy_count} no-policy excluded)`
                : "Loading denominator..."}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Median Processing Time</CardTitle>
            <Clock className="h-4 w-4 text-blue-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview ? formatDuration(overview.overall_processing_stats.median_seconds) : "..."}
            </div>
            <p className="text-xs text-slate-500">
              {overview
                ? `P90: ${formatDuration(overview.overall_processing_stats.p90_seconds)} • ${overview.completed_claims} completed`
                : "Loading..."}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Breached / At-Risk</CardTitle>
            <AlertTriangle className="h-4 w-4 text-amber-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview ? `${overview.sla_breached_count} / ${overview.sla_at_risk_count}` : "..."}
            </div>
            <p className="text-xs text-slate-500">
              {overview
                ? `${overview.sla_paused_count} paused • ${overview.pending_claims} pending claims`
                : "Loading..."}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Active Bottlenecks</CardTitle>
            <Activity className="h-4 w-4 text-rose-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {overview ? overview.active_bottlenecks_count : "..."}
            </div>
            <p className="text-xs text-slate-500">
              {overview
                ? `Pending median age: ${formatDuration(overview.pending_age_stats.median_seconds)}`
                : "Loading..."}
            </p>
          </CardContent>
        </Card>
      </div>

      <Tabs defaultValue="overview" className="space-y-4">
        <TabsList className="flex flex-wrap">
          <TabsTrigger value="overview">Overview & Stage Breakdown</TabsTrigger>
          <TabsTrigger value="clocks">SLA Clocks</TabsTrigger>
          <TabsTrigger value="bottlenecks">Bottlenecks</TabsTrigger>
          <TabsTrigger value="workforce">Departments & Staff</TabsTrigger>
          <TabsTrigger value="policies">SLA Policies</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="space-y-4">
          <div className="grid gap-4 md:grid-cols-3">
            {(overview?.modules ?? []).map((mod) => (
              <Card key={mod.insurance_type}>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base capitalize">{mod.insurance_type} Insurance</CardTitle>
                  <CardDescription>
                    {mod.total_claims} total • {mod.completed_claims} completed • {mod.pending_claims} pending
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-1 text-sm">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Avg / Median:</span>
                    <span className="font-medium">
                      {formatDuration(mod.overall_processing_stats.avg_seconds)} /{" "}
                      {formatDuration(mod.overall_processing_stats.median_seconds)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">P90 / P95:</span>
                    <span className="font-medium">
                      {formatDuration(mod.overall_processing_stats.p90_seconds)} /{" "}
                      {formatDuration(mod.overall_processing_stats.p95_seconds)}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">SLA Compliance:</span>
                    <span className="font-medium">
                      {formatPct(mod.sla_compliance_pct)} ({mod.sla_evaluated_count} eval)
                    </span>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Workflow Stage Processing Times</CardTitle>
              <CardDescription>
                Stage-by-stage turnaround distribution (calendar time) and active backlog counts.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Workflow Stage</th>
                    <th className="py-2 pr-4">Samples</th>
                    <th className="py-2 pr-4">Avg</th>
                    <th className="py-2 pr-4">Median</th>
                    <th className="py-2 pr-4">P90</th>
                    <th className="py-2 pr-4">P95</th>
                    <th className="py-2 pr-4">Backlog</th>
                    <th className="py-2">SLA Compliance</th>
                  </tr>
                </thead>
                <tbody>
                  {(stagesQuery.data ?? []).map((st) => (
                    <tr key={st.stage_key} className="border-b last:border-0">
                      <td className="py-2.5 pr-4 font-medium">{st.stage_label}</td>
                      <td className="py-2.5 pr-4">{st.stats.sample_count}</td>
                      <td className="py-2.5 pr-4">{formatDuration(st.stats.avg_seconds)}</td>
                      <td className="py-2.5 pr-4">{formatDuration(st.stats.median_seconds)}</td>
                      <td className="py-2.5 pr-4">{formatDuration(st.stats.p90_seconds)}</td>
                      <td className="py-2.5 pr-4">{formatDuration(st.stats.p95_seconds)}</td>
                      <td className="py-2.5 pr-4">{st.backlog_count}</td>
                      <td className="py-2.5">
                        {st.sla_compliance_pct !== null ? (
                          <Badge variant={st.sla_compliance_pct >= 85 ? "secondary" : "destructive"}>
                            {formatPct(st.sla_compliance_pct)} ({st.sla_compliant_count}/{st.sla_evaluated_count})
                          </Badge>
                        ) : (
                          <span className="text-xs text-slate-400">No active policy</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="clocks" className="space-y-4">
          <Card>
            <CardHeader className="flex flex-wrap items-center justify-between gap-2 sm:flex-row">
              <div>
                <CardTitle>SLA Clocks & Compliance Ledger</CardTitle>
                <CardDescription>{slaSummaryQuery.data?.denominator_note ?? ""}</CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Input
                  value={actionReason}
                  onChange={(e) => setActionReason(e.target.value)}
                  placeholder="Clock action reason..."
                  className="w-56"
                />
                <Select value={clockStatusFilter} onValueChange={setClockStatusFilter}>
                  <SelectTrigger className="w-40">
                    <SelectValue placeholder="Clock status" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All Statuses</SelectItem>
                    <SelectItem value="RUNNING">Running</SelectItem>
                    <SelectItem value="PAUSED">Paused</SelectItem>
                    <SelectItem value="BREACHED">Breached</SelectItem>
                    <SelectItem value="COMPLETED">Completed</SelectItem>
                    <SelectItem value="REOPENED">Reopened</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {filteredMeasurements.length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">
                  No SLA clock measurements found. Create an SLA policy and click &ldquo;Evaluate SLA Clocks&rdquo;.
                </p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Claim Ref</th>
                      <th className="py-2 pr-4">Module</th>
                      <th className="py-2 pr-4">Stage / Category</th>
                      <th className="py-2 pr-4">Policy Ver</th>
                      <th className="py-2 pr-4">Elapsed / Target</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredMeasurements.map((m) => (
                      <tr key={m.id} className="border-b last:border-0">
                        <td className="py-2.5 pr-4 font-medium">
                          <button
                            type="button"
                            className="text-blue-600 hover:underline"
                            onClick={() => setSelectedMeasurementId(m.id)}
                          >
                            {m.claim_reference}
                          </button>
                        </td>
                        <td className="py-2.5 pr-4 capitalize">{m.insurance_type}</td>
                        <td className="py-2.5 pr-4">{m.sla_category}</td>
                        <td className="py-2.5 pr-4">v{m.policy_version}</td>
                        <td className="py-2.5 pr-4">
                          {formatDuration(m.elapsed_seconds)} / {m.target_minutes_snapshot}m
                        </td>
                        <td className="py-2.5 pr-4">
                          <Badge variant={m.is_breached ? "destructive" : "secondary"}>
                            {m.clock_status}
                          </Badge>
                        </td>
                        <td className="flex flex-wrap gap-1 py-2">
                          {(m.clock_status === "RUNNING" || m.clock_status === "REOPENED") && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                clockActionMutation.mutate({
                                  measurementId: m.id,
                                  action: "pause",
                                  reason: actionReason,
                                })
                              }
                            >
                              <PauseCircle className="mr-1 h-3.5 w-3.5" />
                              Pause
                            </Button>
                          )}
                          {m.clock_status === "PAUSED" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                clockActionMutation.mutate({
                                  measurementId: m.id,
                                  action: "resume",
                                  reason: actionReason,
                                })
                              }
                            >
                              <PlayCircle className="mr-1 h-3.5 w-3.5" />
                              Resume
                            </Button>
                          )}
                          {m.clock_status !== "COMPLETED" && m.clock_status !== "STOPPED" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                clockActionMutation.mutate({
                                  measurementId: m.id,
                                  action: "stop",
                                  reason: actionReason,
                                })
                              }
                            >
                              <StopCircle className="mr-1 h-3.5 w-3.5" />
                              Stop
                            </Button>
                          )}
                          {(m.clock_status === "COMPLETED" || m.clock_status === "STOPPED") && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                clockActionMutation.mutate({
                                  measurementId: m.id,
                                  action: "reopen",
                                  reason: actionReason,
                                })
                              }
                            >
                              <RotateCcw className="mr-1 h-3.5 w-3.5" />
                              Reopen
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="bottlenecks" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Operational Bottlenecks</CardTitle>
              <CardDescription>
                Stages exceeding configured sample-size, P90 wait, or breach-rate thresholds.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(bottlenecksQuery.data ?? []).length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">
                  No operational bottlenecks detected for current thresholds.
                </p>
              ) : (
                (bottlenecksQuery.data ?? []).map((b) => (
                  <div
                    key={b.id}
                    className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-semibold">
                        {b.bottleneck_reference} • {b.workflow_stage} ({b.insurance_type})
                      </div>
                      <Badge variant={b.status === "ACTIVE" ? "destructive" : "secondary"}>
                        {b.status}
                      </Badge>
                    </div>
                    <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                      {b.recommendation}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-4 text-xs text-slate-500">
                      <span>Affected: {b.affected_count}</span>
                      <span>Median wait: {formatDuration(b.median_wait_seconds)}</span>
                      <span>P90 wait: {formatDuration(b.p90_wait_seconds)}</span>
                      <span>Breach rate: {b.breach_rate_pct}%</span>
                      {b.department_name && <span>Dept: {b.department_name}</span>}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="workforce" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Department Workload & Turnaround</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Department</th>
                    <th className="py-2 pr-4">Active Staff</th>
                    <th className="py-2 pr-4">Active Tasks</th>
                    <th className="py-2 pr-4">Completed</th>
                    <th className="py-2 pr-4">Median Turnaround</th>
                    <th className="py-2">SLA Compliance</th>
                  </tr>
                </thead>
                <tbody>
                  {(departmentsQuery.data ?? []).map((d) => (
                    <tr key={d.department_name} className="border-b last:border-0">
                      <td className="py-2.5 pr-4 font-medium">{d.department_name}</td>
                      <td className="py-2.5 pr-4">{d.staff_count}</td>
                      <td className="py-2.5 pr-4">{d.active_assignments}</td>
                      <td className="py-2.5 pr-4">{d.completed_assignments}</td>
                      <td className="py-2.5 pr-4">
                        {formatDuration(d.turnaround_stats.median_seconds)}
                      </td>
                      <td className="py-2.5">{formatPct(d.sla_compliance_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Staff Workload & Acknowledgement Analytics</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Staff Member</th>
                    <th className="py-2 pr-4">Role / Dept</th>
                    <th className="py-2 pr-4">Capacity</th>
                    <th className="py-2 pr-4">Completed</th>
                    <th className="py-2 pr-4">Avg Ack</th>
                    <th className="py-2 pr-4">Avg Turnaround</th>
                    <th className="py-2">SLA Breaches</th>
                  </tr>
                </thead>
                <tbody>
                  {(staffWorkloadQuery.data ?? []).map((s) => (
                    <tr key={s.staff_user_id} className="border-b last:border-0">
                      <td className="py-2.5 pr-4 font-medium">{s.full_name}</td>
                      <td className="py-2.5 pr-4">
                        {s.role} {s.department_name ? `(${s.department_name})` : ""}
                      </td>
                      <td className="py-2.5 pr-4">
                        {s.active_assignments}/{s.maximum_active_assignments} (
                        {formatPct(s.utilization_pct)})
                      </td>
                      <td className="py-2.5 pr-4">{s.completed_assignments}</td>
                      <td className="py-2.5 pr-4">
                        {formatDuration(s.avg_acknowledgement_seconds)}
                      </td>
                      <td className="py-2.5 pr-4">{formatDuration(s.avg_turnaround_seconds)}</td>
                      <td className="py-2.5">{s.breached_sla_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="policies" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Sliders className="h-4 w-4" />
                Create Versioned SLA Policy
              </CardTitle>
              <CardDescription>
                Updating an existing policy increments its version without rewriting historical SLA measurements.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 md:grid-cols-3">
              <Input
                value={policyCode}
                onChange={(e) => setPolicyCode(e.target.value)}
                placeholder="Policy Code"
              />
              <Input
                value={policyName}
                onChange={(e) => setPolicyName(e.target.value)}
                placeholder="Policy Name"
              />
              <Select value={slaCategory} onValueChange={setSlaCategory}>
                <SelectTrigger>
                  <SelectValue placeholder="SLA Category" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="initial_assignment">Initial Assignment</SelectItem>
                  <SelectItem value="staff_acknowledgement">Staff Acknowledgement</SelectItem>
                  <SelectItem value="claims_officer_assessment">Claims Officer Assessment</SelectItem>
                  <SelectItem value="decision_review">Decision Review</SelectItem>
                  <SelectItem value="settlement_processing">Settlement Processing</SelectItem>
                  <SelectItem value="overall_claim_processing">Overall Claim Processing</SelectItem>
                </SelectContent>
              </Select>
              <Select value={policyInsType} onValueChange={setPolicyInsType}>
                <SelectTrigger>
                  <SelectValue placeholder="Module" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Modules</SelectItem>
                  <SelectItem value="motor">Motor</SelectItem>
                  <SelectItem value="health">Health</SelectItem>
                  <SelectItem value="life">Life</SelectItem>
                </SelectContent>
              </Select>
              <Input
                type="number"
                value={targetMinutes}
                onChange={(e) => setTargetMinutes(e.target.value)}
                placeholder="Target (minutes)"
              />
              <div className="flex gap-2">
                <Input
                  type="number"
                  value={warningMinutes}
                  onChange={(e) => setWarningMinutes(e.target.value)}
                  placeholder="Warning (minutes)"
                />
                <Button
                  onClick={() => createPolicyMutation.mutate()}
                  disabled={createPolicyMutation.isPending}
                >
                  Create
                </Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Configured SLA Policies</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Code</th>
                    <th className="py-2 pr-4">Name</th>
                    <th className="py-2 pr-4">Category / Module</th>
                    <th className="py-2 pr-4">Target / Warning</th>
                    <th className="py-2 pr-4">Version</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {(policiesQuery.data ?? []).map((p) => (
                    <tr key={p.id} className="border-b last:border-0">
                      <td className="py-2.5 pr-4 font-mono text-xs">{p.policy_code}</td>
                      <td className="py-2.5 pr-4 font-medium">{p.name}</td>
                      <td className="py-2.5 pr-4">
                        {p.sla_category} ({p.insurance_type})
                      </td>
                      <td className="py-2.5 pr-4">
                        {p.target_minutes}m / {p.warning_threshold_minutes}m
                      </td>
                      <td className="py-2.5 pr-4">v{p.policy_version}</td>
                      <td className="py-2.5">
                        <Badge variant={p.is_active ? "secondary" : "outline"}>
                          {p.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      {selectedMeasurementId && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="SLA Measurement Detail"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-xl bg-white p-6 shadow-xl dark:bg-slate-900">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-lg font-semibold">
                SLA Clock Audit Trail —{" "}
                {measurementDetailQuery.data?.measurement.claim_reference ?? "Loading..."}
              </h3>
              <Button variant="ghost" size="sm" onClick={() => setSelectedMeasurementId(null)}>
                Close
              </Button>
            </div>
            {measurementDetailQuery.data && (
              <div className="mt-4 space-y-4">
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <span className="text-slate-500">Status:</span>{" "}
                    <strong>{measurementDetailQuery.data.measurement.clock_status}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Elapsed:</span>{" "}
                    <strong>
                      {formatDuration(measurementDetailQuery.data.measurement.elapsed_seconds)}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Target Snapshot:</span>{" "}
                    <strong>
                      {measurementDetailQuery.data.measurement.target_minutes_snapshot}m (v
                      {measurementDetailQuery.data.measurement.policy_version})
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Paused Total:</span>{" "}
                    <strong>
                      {formatDuration(
                        measurementDetailQuery.data.measurement.accumulated_pause_seconds
                      )}
                    </strong>
                  </div>
                </div>
                <div className="space-y-2">
                  <h4 className="text-sm font-semibold">Clock Events</h4>
                  {measurementDetailQuery.data.events.map((ev) => (
                    <div
                      key={ev.id}
                      className="flex items-center justify-between rounded border px-3 py-2 text-xs"
                    >
                      <div>
                        <Badge variant="outline" className="mr-2">
                          {ev.event_type}
                        </Badge>
                        <span>{ev.reason}</span>
                      </div>
                      <span className="text-slate-500">
                        {new Date(ev.occurred_at).toLocaleString()}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
