import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  FileBarChart2,
  FilterX,
  RefreshCw,
  Search,
  ShieldAlert,
  TrendingUp,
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
import { env } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";

interface AdminReportMetricBucket {
  key: string;
  label: string;
  count: number;
  percentage: number;
}

interface AdminCategoryBreakdownItem {
  insurance_type: string;
  label: string;
  total_claims: number;
  percentage: number;
  open_claims: number;
  approved_claims: number;
  rejected_claims: number;
  settled_claims: number;
}

interface AdminOperationalAttentionItem {
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  canonical_status: string;
  status_label: string;
  attention_reason: string;
  submitted_at: string;
  assigned_staff_name: string | null;
}

interface AdminReportsOverviewResponse {
  generated_at: string;
  total_claims: number;
  new_claims: number;
  unassigned_claims: number;
  in_progress_claims: number;
  awaiting_documents_claims: number;
  awaiting_assessment_claims: number;
  decision_pending_claims: number;
  approved_claims: number;
  rejected_claims: number;
  settlement_processing_claims: number;
  settled_claims: number;
  total_claimed_amount_paise: number;
  total_approved_amount_paise: number;
  total_settled_amount_paise: number;
  category_breakdown: AdminCategoryBreakdownItem[];
  status_distribution: AdminReportMetricBucket[];
  attention_items: AdminOperationalAttentionItem[];
}

interface AdminClaimReportItem {
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  customer_id: string;
  customer_name: string;
  policy_reference: string;
  claim_type: string;
  raw_status: string;
  canonical_status: string;
  status_label: string;
  assignment_status: string;
  assigned_staff_id: string | null;
  assigned_staff_name: string | null;
  claimed_amount_paise: number | null;
  approved_amount_paise: number | null;
  settled_amount_paise: number | null;
  assessment_status: string | null;
  decision_reference: string | null;
  decision_status: string | null;
  settlement_status: string | null;
  submitted_at: string;
  updated_at: string;
}

interface AdminClaimsReportListResponse {
  generated_at: string;
  total: number;
  page: number;
  page_size: number;
  items: AdminClaimReportItem[];
}

interface AdminSubmissionTrendPoint {
  period: string;
  total: number;
  motor: number;
  health: number;
  life: number;
}

interface AdminSubmissionTrendsResponse {
  generated_at: string;
  granularity: string;
  points: AdminSubmissionTrendPoint[];
}

interface AdminDecisionReportItem {
  decision_id: string;
  decision_reference: string;
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  decision_type: string;
  decision_status: string;
  approved_amount_paise: number | null;
  authority_reference: string | null;
  reviewer_role: string;
  reviewer_name: string | null;
  submitted_at: string | null;
  created_at: string;
}

interface AdminDecisionsReportResponse {
  generated_at: string;
  total: number;
  approved_count: number;
  rejected_count: number;
  pending_or_returned_count: number;
  total_approved_amount_paise: number;
  items: AdminDecisionReportItem[];
}

interface AdminSettlementReportItem {
  settlement_id: string;
  settlement_reference: string;
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  settlement_status: string;
  net_payable_paise: number;
  paid_at: string | null;
  created_at: string;
}

interface AdminSettlementsReportResponse {
  generated_at: string;
  total: number;
  paid_count: number;
  processing_count: number;
  total_paid_amount_paise: number;
  items: AdminSettlementReportItem[];
}

function formatInr(paise: number | null | undefined): string {
  if (paise === null || paise === undefined) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(paise / 100);
}

function formatUtc(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function statusBadgeVariant(status: string): "default" | "secondary" | "destructive" | "outline" {
  if (status === "approved" || status === "settled") return "default";
  if (status === "rejected") return "destructive";
  if (status === "submitted" || status === "awaiting_documents" || status === "decision_pending") {
    return "secondary";
  }
  return "outline";
}

export function AdminReportsWorkspace({ globalSearch = "" }: { globalSearch?: string }) {
  const [activeTab, setActiveTab] = useState("overview");
  const [insuranceType, setInsuranceType] = useState("all");
  const [claimStatus, setClaimStatus] = useState("all");
  const [assignmentStatus, setAssignmentStatus] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [searchText, setSearchText] = useState(globalSearch);
  const [sortOrder, setSortOrder] = useState("newest");
  const [granularity, setGranularity] = useState("daily");
  const [page, setPage] = useState(1);
  const [selectedClaim, setSelectedClaim] = useState<AdminClaimReportItem | null>(null);
  const [isExporting, setIsExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  useEffect(() => {
    setSearchText(globalSearch);
    setPage(1);
  }, [globalSearch]);

  const sharedParams = useMemo(() => {
    const qs = new URLSearchParams();
    if (insuranceType !== "all") qs.set("insurance_type", insuranceType);
    if (dateFrom) qs.set("date_from", `${dateFrom}T00:00:00Z`);
    if (dateTo) qs.set("date_to", `${dateTo}T23:59:59Z`);
    return qs;
  }, [insuranceType, dateFrom, dateTo]);

  const claimsParams = useMemo(() => {
    const qs = new URLSearchParams(sharedParams);
    if (claimStatus !== "all") qs.set("claim_status", claimStatus);
    if (assignmentStatus !== "all") qs.set("assignment_status", assignmentStatus);
    if (searchText.trim()) qs.set("search", searchText.trim());
    qs.set("sort", sortOrder);
    qs.set("page", String(page));
    qs.set("page_size", "20");
    return qs;
  }, [sharedParams, claimStatus, assignmentStatus, searchText, sortOrder, page]);

  const overviewQuery = useQuery({
    queryKey: ["admin-reports-overview", sharedParams.toString()],
    queryFn: () =>
      apiRequest<AdminReportsOverviewResponse>(
        `/admin/reports/overview${sharedParams.toString() ? `?${sharedParams.toString()}` : ""}`
      ),
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  });

  const claimsQuery = useQuery({
    queryKey: ["admin-reports-claims", claimsParams.toString()],
    queryFn: () =>
      apiRequest<AdminClaimsReportListResponse>(`/admin/reports/claims?${claimsParams.toString()}`),
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  });

  const trendsQuery = useQuery({
    queryKey: ["admin-reports-trends", sharedParams.toString(), granularity],
    queryFn: () => {
      const qs = new URLSearchParams(sharedParams);
      qs.set("granularity", granularity);
      return apiRequest<AdminSubmissionTrendsResponse>(`/admin/reports/submission-trends?${qs.toString()}`);
    },
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  });

  const decisionsQuery = useQuery({
    queryKey: ["admin-reports-decisions", dateFrom, dateTo],
    queryFn: () => {
      const qs = new URLSearchParams();
      if (dateFrom) qs.set("date_from", `${dateFrom}T00:00:00Z`);
      if (dateTo) qs.set("date_to", `${dateTo}T23:59:59Z`);
      return apiRequest<AdminDecisionsReportResponse>(
        `/admin/reports/decisions${qs.toString() ? `?${qs.toString()}` : ""}`
      );
    },
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  });

  const settlementsQuery = useQuery({
    queryKey: ["admin-reports-settlements", dateFrom, dateTo],
    queryFn: () => {
      const qs = new URLSearchParams();
      if (dateFrom) qs.set("date_from", `${dateFrom}T00:00:00Z`);
      if (dateTo) qs.set("date_to", `${dateTo}T23:59:59Z`);
      return apiRequest<AdminSettlementsReportResponse>(
        `/admin/reports/settlements${qs.toString() ? `?${qs.toString()}` : ""}`
      );
    },
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  });

  const handleRefreshAll = () => {
    void overviewQuery.refetch();
    void claimsQuery.refetch();
    void trendsQuery.refetch();
    void decisionsQuery.refetch();
    void settlementsQuery.refetch();
  };

  const handleResetFilters = () => {
    setInsuranceType("all");
    setClaimStatus("all");
    setAssignmentStatus("all");
    setDateFrom("");
    setDateTo("");
    setSearchText("");
    setSortOrder("newest");
    setPage(1);
  };

  const drillDownToClaims = (opts: { status?: string; assignment?: string; type?: string }) => {
    if (opts.type !== undefined) setInsuranceType(opts.type);
    if (opts.status !== undefined) setClaimStatus(opts.status);
    if (opts.assignment !== undefined) setAssignmentStatus(opts.assignment);
    setPage(1);
    setActiveTab("claims");
  };

  const handleExportCsv = async () => {
    setIsExporting(true);
    setExportError(null);
    try {
      const supabase = getSupabaseClient();
      const { data } = await supabase.auth.getSession();
      const token = data.session?.access_token;
      const exportParams = new URLSearchParams(sharedParams);
      if (claimStatus !== "all") exportParams.set("claim_status", claimStatus);
      if (assignmentStatus !== "all") exportParams.set("assignment_status", assignmentStatus);
      if (searchText.trim()) exportParams.set("search", searchText.trim());

      const res = await fetch(
        `${env.apiBaseUrl}/admin/reports/claims/export${
          exportParams.toString() ? `?${exportParams.toString()}` : ""
        }`,
        {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        }
      );
      if (!res.ok) {
        throw new Error(`Export failed with HTTP ${res.status}`);
      }
      const csvBlob = await res.blob();
      const url = URL.createObjectURL(csvBlob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "admin-claims-report.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Failed to export CSV report");
    } finally {
      setIsExporting(false);
    }
  };

  const overview = overviewQuery.data;
  const claimsData = claimsQuery.data;
  const trendsData = trendsQuery.data;
  const maxTrendTotal = Math.max(1, ...(trendsData?.points.map((p) => p.total) ?? [1]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Operations Monitoring &amp; Claim Reporting</h2>
          <p className="text-sm text-muted-foreground">
            Authoritative cross-line reporting across Motor, Health, and Life insurance claims.
            {overview?.generated_at ? ` Last refreshed ${formatUtc(overview.generated_at)}.` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleRefreshAll}
            disabled={overviewQuery.isFetching || claimsQuery.isFetching}
          >
            <RefreshCw
              className={`mr-1.5 h-4 w-4 ${overviewQuery.isFetching ? "animate-spin" : ""}`}
            />
            Refresh Reports
          </Button>
          <Button size="sm" onClick={handleExportCsv} disabled={isExporting}>
            <Download className="mr-1.5 h-4 w-4" />
            {isExporting ? "Exporting..." : "Export CSV"}
          </Button>
        </div>
      </div>

      {exportError && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Export Error</AlertTitle>
          <AlertDescription>{exportError}</AlertDescription>
        </Alert>
      )}

      {overviewQuery.isError && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Reporting Data Unavailable</AlertTitle>
          <AlertDescription>
            Unable to load authoritative claim metrics right now. Please try refreshing.
          </AlertDescription>
        </Alert>
      )}

      {/* Filter Bar */}
      <Card>
        <CardContent className="pt-5">
          <div className="grid gap-3 md:grid-cols-6">
            <div className="relative md:col-span-2">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                aria-label="Search claims report"
                placeholder="Search claim ref, policy, customer, staff..."
                className="pl-8"
                value={searchText}
                onChange={(e) => {
                  setSearchText(e.target.value);
                  setPage(1);
                }}
              />
            </div>

            <Select
              value={insuranceType}
              onValueChange={(val) => {
                setInsuranceType(val);
                setPage(1);
              }}
            >
              <SelectTrigger aria-label="Insurance category">
                <SelectValue placeholder="Insurance Type" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Categories</SelectItem>
                <SelectItem value="motor">Motor Insurance</SelectItem>
                <SelectItem value="health">Health Insurance</SelectItem>
                <SelectItem value="life">Life Insurance</SelectItem>
              </SelectContent>
            </Select>

            <Select
              value={claimStatus}
              onValueChange={(val) => {
                setClaimStatus(val);
                setPage(1);
              }}
            >
              <SelectTrigger aria-label="Claim status">
                <SelectValue placeholder="Claim Status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Statuses</SelectItem>
                <SelectItem value="submitted">New / Submitted</SelectItem>
                <SelectItem value="awaiting_documents">Awaiting Documents</SelectItem>
                <SelectItem value="in_progress">In Progress / Under Review</SelectItem>
                <SelectItem value="awaiting_assessment">Awaiting Assessment</SelectItem>
                <SelectItem value="decision_pending">Decision Pending</SelectItem>
                <SelectItem value="approved">Approved</SelectItem>
                <SelectItem value="rejected">Rejected</SelectItem>
                <SelectItem value="settlement_processing">Settlement Processing</SelectItem>
                <SelectItem value="settled">Settled</SelectItem>
              </SelectContent>
            </Select>

            <Select
              value={assignmentStatus}
              onValueChange={(val) => {
                setAssignmentStatus(val);
                setPage(1);
              }}
            >
              <SelectTrigger aria-label="Assignment status">
                <SelectValue placeholder="Assignment" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Assignments</SelectItem>
                <SelectItem value="assigned">Assigned</SelectItem>
                <SelectItem value="unassigned">Unassigned</SelectItem>
              </SelectContent>
            </Select>

            <Button variant="ghost" size="sm" onClick={handleResetFilters} className="justify-start">
              <FilterX className="mr-1.5 h-4 w-4" />
              Reset Filters
            </Button>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
            <label className="flex items-center gap-1.5">
              From:
              <Input
                type="date"
                aria-label="Date from"
                className="h-8 w-36"
                value={dateFrom}
                onChange={(e) => {
                  setDateFrom(e.target.value);
                  setPage(1);
                }}
              />
            </label>
            <label className="flex items-center gap-1.5">
              To:
              <Input
                type="date"
                aria-label="Date to"
                className="h-8 w-36"
                value={dateTo}
                onChange={(e) => {
                  setDateTo(e.target.value);
                  setPage(1);
                }}
              />
            </label>
          </div>
        </CardContent>
      </Card>

      {/* KPI Summary Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Card
          className="cursor-pointer transition hover:border-primary/50"
          onClick={() => drillDownToClaims({ status: "all", assignment: "all" })}
        >
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>Total Claims</span>
              <FileBarChart2 className="h-4 w-4 text-primary" />
            </CardDescription>
            <CardTitle className="text-2xl">{overview?.total_claims ?? "—"}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Claimed: {formatInr(overview?.total_claimed_amount_paise)}
          </CardContent>
        </Card>

        <Card
          className="cursor-pointer transition hover:border-primary/50"
          onClick={() => drillDownToClaims({ assignment: "unassigned", status: "all" })}
        >
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>Unassigned / New</span>
              <ShieldAlert className="h-4 w-4 text-amber-500" />
            </CardDescription>
            <CardTitle className="text-2xl">
              {overview ? `${overview.unassigned_claims} / ${overview.new_claims}` : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Unassigned vs newly submitted
          </CardContent>
        </Card>

        <Card
          className="cursor-pointer transition hover:border-primary/50"
          onClick={() => drillDownToClaims({ status: "in_progress", assignment: "all" })}
        >
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>In Progress / Pending</span>
              <Clock className="h-4 w-4 text-blue-500" />
            </CardDescription>
            <CardTitle className="text-2xl">
              {overview
                ? overview.in_progress_claims +
                  overview.awaiting_documents_claims +
                  overview.awaiting_assessment_claims +
                  overview.decision_pending_claims
                : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Docs: {overview?.awaiting_documents_claims ?? 0} · Decision:{" "}
            {overview?.decision_pending_claims ?? 0}
          </CardContent>
        </Card>

        <Card
          className="cursor-pointer transition hover:border-primary/50"
          onClick={() => drillDownToClaims({ status: "approved", assignment: "all" })}
        >
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>Approved / Settled</span>
              <CheckCircle2 className="h-4 w-4 text-emerald-500" />
            </CardDescription>
            <CardTitle className="text-2xl">
              {overview ? overview.approved_claims + overview.settled_claims : "—"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Approved: {formatInr(overview?.total_approved_amount_paise)}
          </CardContent>
        </Card>

        <Card
          className="cursor-pointer transition hover:border-primary/50"
          onClick={() => drillDownToClaims({ status: "rejected", assignment: "all" })}
        >
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>Rejected Claims</span>
              <AlertTriangle className="h-4 w-4 text-destructive" />
            </CardDescription>
            <CardTitle className="text-2xl">{overview?.rejected_claims ?? "—"}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Settled payout: {formatInr(overview?.total_settled_amount_paise)}
          </CardContent>
        </Card>
      </div>

      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="overview">Overview &amp; Trends</TabsTrigger>
          <TabsTrigger value="claims">
            All Claims ({claimsData?.total ?? overview?.total_claims ?? 0})
          </TabsTrigger>
          <TabsTrigger value="decisions">Decisions &amp; Settlements</TabsTrigger>
        </TabsList>

        <TabsContent value="overview" className="space-y-6 pt-3">
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Insurance Category Breakdown */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Insurance Category Breakdown</CardTitle>
                <CardDescription>
                  Volume and lifecycle split across Motor, Health, and Life claims.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b text-left text-xs text-muted-foreground">
                        <th className="py-2 pr-3 font-medium">Category</th>
                        <th className="py-2 pr-3 text-right font-medium">Total</th>
                        <th className="py-2 pr-3 text-right font-medium">Share</th>
                        <th className="py-2 pr-3 text-right font-medium">Open</th>
                        <th className="py-2 text-right font-medium">Approved/Settled</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(overview?.category_breakdown ?? []).map((cat) => (
                        <tr
                          key={cat.insurance_type}
                          className="cursor-pointer border-b last:border-0 hover:bg-muted/40"
                          onClick={() => drillDownToClaims({ type: cat.insurance_type, status: "all" })}
                        >
                          <td className="py-2.5 pr-3 font-medium">{cat.label}</td>
                          <td className="py-2.5 pr-3 text-right">{cat.total_claims}</td>
                          <td className="py-2.5 pr-3 text-right">{cat.percentage}%</td>
                          <td className="py-2.5 pr-3 text-right">{cat.open_claims}</td>
                          <td className="py-2.5 text-right">
                            {cat.approved_claims + cat.settled_claims}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>

            {/* Status Distribution */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Status Distribution</CardTitle>
                <CardDescription>
                  Click any status bucket to open filtered claims.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {(overview?.status_distribution ?? []).map((bucket) => (
                  <button
                    key={bucket.key}
                    type="button"
                    onClick={() => drillDownToClaims({ status: bucket.key, assignment: "all" })}
                    className="block w-full text-left"
                  >
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="font-medium">{bucket.label}</span>
                      <span className="text-muted-foreground">
                        {bucket.count} ({bucket.percentage}%)
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full bg-primary transition-all"
                        style={{ width: `${Math.min(100, bucket.percentage)}%` }}
                      />
                    </div>
                  </button>
                ))}
              </CardContent>
            </Card>
          </div>

          {/* Submission Trends */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <TrendingUp className="h-4 w-4 text-primary" />
                  Claim Submission Trends
                </CardTitle>
                <CardDescription>Submitted claims grouped over time by insurance line.</CardDescription>
              </div>
              <Select value={granularity} onValueChange={setGranularity}>
                <SelectTrigger className="w-32" aria-label="Trend granularity">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="daily">Daily</SelectItem>
                  <SelectItem value="weekly">Weekly</SelectItem>
                  <SelectItem value="monthly">Monthly</SelectItem>
                </SelectContent>
              </Select>
            </CardHeader>
            <CardContent>
              {!trendsData || trendsData.points.length === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No submitted claims match the current date or category filters.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {trendsData.points.slice(-12).map((pt) => (
                    <div key={pt.period} className="grid grid-cols-12 items-center gap-3 text-xs">
                      <div className="col-span-3 font-mono text-muted-foreground">{pt.period}</div>
                      <div className="col-span-6">
                        <div className="h-2.5 w-full overflow-hidden rounded-full bg-muted">
                          <div
                            className="h-full rounded-full bg-primary"
                            style={{ width: `${(pt.total / maxTrendTotal) * 100}%` }}
                          />
                        </div>
                      </div>
                      <div className="col-span-3 text-right">
                        <span className="font-semibold">{pt.total}</span>{" "}
                        <span className="text-muted-foreground">
                          (M:{pt.motor} H:{pt.health} L:{pt.life})
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Operational Attention Queue */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Operational Attention Queue</CardTitle>
              <CardDescription>
                Oldest open claims that are unassigned or awaiting documents, assessment, or decision.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {!overview || overview.attention_items.length === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No claims currently require immediate operational attention.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b text-left text-xs text-muted-foreground">
                        <th className="py-2 pr-3 font-medium">Claim Ref</th>
                        <th className="py-2 pr-3 font-medium">Line</th>
                        <th className="py-2 pr-3 font-medium">Status</th>
                        <th className="py-2 pr-3 font-medium">Attention Reason</th>
                        <th className="py-2 pr-3 font-medium">Assigned Staff</th>
                        <th className="py-2 font-medium">Submitted</th>
                      </tr>
                    </thead>
                    <tbody>
                      {overview.attention_items.map((att) => (
                        <tr key={att.claim_id} className="border-b last:border-0">
                          <td className="py-2.5 pr-3 font-mono text-xs font-medium">
                            {att.claim_reference}
                          </td>
                          <td className="py-2.5 pr-3 uppercase">{att.insurance_type}</td>
                          <td className="py-2.5 pr-3">
                            <Badge variant={statusBadgeVariant(att.canonical_status)}>
                              {att.status_label}
                            </Badge>
                          </td>
                          <td className="py-2.5 pr-3 text-xs">{att.attention_reason}</td>
                          <td className="py-2.5 pr-3 text-xs">
                            {att.assigned_staff_name ?? "Unassigned"}
                          </td>
                          <td className="py-2.5 text-xs text-muted-foreground">
                            {formatUtc(att.submitted_at)}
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

        <TabsContent value="claims" className="space-y-4 pt-3">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base">All Submitted Claims</CardTitle>
                <CardDescription>
                  Server-filtered, de-duplicated claim records reconciling with overview metrics.
                </CardDescription>
              </div>
              <Select value={sortOrder} onValueChange={setSortOrder}>
                <SelectTrigger className="w-40" aria-label="Sort claims">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="newest">Newest First</SelectItem>
                  <SelectItem value="oldest">Oldest First</SelectItem>
                  <SelectItem value="updated_desc">Recently Updated</SelectItem>
                </SelectContent>
              </Select>
            </CardHeader>
            <CardContent>
              {claimsQuery.isLoading ? (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  Loading claim reports...
                </p>
              ) : !claimsData || claimsData.items.length === 0 ? (
                <p className="py-8 text-center text-sm text-muted-foreground">
                  No claims found matching your filters.
                </p>
              ) : (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b text-left text-xs text-muted-foreground">
                          <th className="py-2 pr-3 font-medium">Claim Ref</th>
                          <th className="py-2 pr-3 font-medium">Type</th>
                          <th className="py-2 pr-3 font-medium">Customer</th>
                          <th className="py-2 pr-3 font-medium">Policy Ref</th>
                          <th className="py-2 pr-3 font-medium">Status</th>
                          <th className="py-2 pr-3 font-medium">Assigned Staff</th>
                          <th className="py-2 pr-3 text-right font-medium">Claimed</th>
                          <th className="py-2 pr-3 font-medium">Submitted</th>
                          <th className="py-2 text-right font-medium">Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {claimsData.items.map((item) => (
                          <tr
                            key={`${item.insurance_type}-${item.claim_id}`}
                            className="border-b last:border-0"
                          >
                            <td className="py-2.5 pr-3 font-mono text-xs font-medium">
                              {item.claim_reference}
                            </td>
                            <td className="py-2.5 pr-3 uppercase">{item.insurance_type}</td>
                            <td className="py-2.5 pr-3">{item.customer_name}</td>
                            <td className="py-2.5 pr-3 font-mono text-xs">{item.policy_reference}</td>
                            <td className="py-2.5 pr-3">
                              <Badge variant={statusBadgeVariant(item.canonical_status)}>
                                {item.status_label}
                              </Badge>
                            </td>
                            <td className="py-2.5 pr-3 text-xs">
                              {item.assigned_staff_name ?? "Unassigned"}
                            </td>
                            <td className="py-2.5 pr-3 text-right text-xs">
                              {formatInr(item.claimed_amount_paise)}
                            </td>
                            <td className="py-2.5 pr-3 text-xs text-muted-foreground">
                              {formatUtc(item.submitted_at)}
                            </td>
                            <td className="py-2.5 text-right">
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => setSelectedClaim(item)}
                              >
                                Inspect
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="mt-4 flex items-center justify-between text-xs text-muted-foreground">
                    <span>
                      Showing page {claimsData.page} of{" "}
                      {Math.max(1, Math.ceil(claimsData.total / claimsData.page_size))} ({claimsData.total}{" "}
                      total claims)
                    </span>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={page <= 1}
                        onClick={() => setPage((p) => Math.max(1, p - 1))}
                      >
                        Previous
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={page * claimsData.page_size >= claimsData.total}
                        onClick={() => setPage((p) => p + 1)}
                      >
                        Next
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="decisions" className="space-y-6 pt-3">
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Authorised Claim Decisions</CardTitle>
                <CardDescription>
                  Approved: {decisionsQuery.data?.approved_count ?? 0} · Rejected:{" "}
                  {decisionsQuery.data?.rejected_count ?? 0} · Total Approved:{" "}
                  {formatInr(decisionsQuery.data?.total_approved_amount_paise)}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!decisionsQuery.data || decisionsQuery.data.items.length === 0 ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    No recorded decisions in this period.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b text-left text-xs text-muted-foreground">
                          <th className="py-2 pr-3 font-medium">Decision Ref</th>
                          <th className="py-2 pr-3 font-medium">Claim</th>
                          <th className="py-2 pr-3 font-medium">Outcome</th>
                          <th className="py-2 text-right font-medium">Approved</th>
                        </tr>
                      </thead>
                      <tbody>
                        {decisionsQuery.data.items.slice(0, 15).map((d) => (
                          <tr key={d.decision_id} className="border-b last:border-0">
                            <td className="py-2.5 pr-3 font-mono text-xs">{d.decision_reference}</td>
                            <td className="py-2.5 pr-3 font-mono text-xs">{d.claim_reference}</td>
                            <td className="py-2.5 pr-3">
                              <Badge variant="outline">{d.decision_status}</Badge>
                            </td>
                            <td className="py-2.5 text-right text-xs">
                              {formatInr(d.approved_amount_paise)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Claim Settlements</CardTitle>
                <CardDescription>
                  Paid: {settlementsQuery.data?.paid_count ?? 0} · Processing:{" "}
                  {settlementsQuery.data?.processing_count ?? 0} · Total Paid:{" "}
                  {formatInr(settlementsQuery.data?.total_paid_amount_paise)}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!settlementsQuery.data || settlementsQuery.data.items.length === 0 ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    No recorded settlements in this period.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b text-left text-xs text-muted-foreground">
                          <th className="py-2 pr-3 font-medium">Settlement Ref</th>
                          <th className="py-2 pr-3 font-medium">Claim</th>
                          <th className="py-2 pr-3 font-medium">Status</th>
                          <th className="py-2 text-right font-medium">Net Payable</th>
                        </tr>
                      </thead>
                      <tbody>
                        {settlementsQuery.data.items.slice(0, 15).map((s) => (
                          <tr key={s.settlement_id} className="border-b last:border-0">
                            <td className="py-2.5 pr-3 font-mono text-xs">{s.settlement_reference}</td>
                            <td className="py-2.5 pr-3 font-mono text-xs">{s.claim_reference}</td>
                            <td className="py-2.5 pr-3">
                              <Badge variant="outline">{s.settlement_status}</Badge>
                            </td>
                            <td className="py-2.5 text-right text-xs">
                              {formatInr(s.net_payable_paise)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>

      {selectedClaim && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Claim Operational Summary — ${selectedClaim.claim_reference}`}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <Card className="w-full max-w-lg">
            <CardHeader className="flex flex-row items-start justify-between gap-4">
              <div>
                <CardTitle className="text-base">
                  Claim Operational Summary — {selectedClaim.claim_reference}
                </CardTitle>
                <CardDescription>
                  Authoritative reporting record for {selectedClaim.insurance_type.toUpperCase()} claim
                </CardDescription>
              </div>
              <Button size="sm" variant="ghost" onClick={() => setSelectedClaim(null)}>
                Close
              </Button>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <p className="text-xs text-muted-foreground">Customer</p>
                <p className="font-medium">{selectedClaim.customer_name}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Policy Reference</p>
                <p className="font-mono text-xs font-medium">{selectedClaim.policy_reference}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Operational Status</p>
                <Badge variant={statusBadgeVariant(selectedClaim.canonical_status)}>
                  {selectedClaim.status_label}
                </Badge>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Assigned Staff</p>
                <p className="font-medium">{selectedClaim.assigned_staff_name ?? "Unassigned"}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Claimed Amount</p>
                <p className="font-medium">{formatInr(selectedClaim.claimed_amount_paise)}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Approved / Settled</p>
                <p className="font-medium">
                  {formatInr(selectedClaim.approved_amount_paise)} /{" "}
                  {formatInr(selectedClaim.settled_amount_paise)}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Assessment Status</p>
                <p className="font-medium">{selectedClaim.assessment_status ?? "—"}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Decision Status</p>
                <p className="font-medium">
                  {selectedClaim.decision_reference
                    ? `${selectedClaim.decision_reference} (${selectedClaim.decision_status})`
                    : "—"}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Submitted</p>
                <p className="text-xs">{formatUtc(selectedClaim.submitted_at)}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">Last Updated</p>
                <p className="text-xs">{formatUtc(selectedClaim.updated_at)}</p>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
