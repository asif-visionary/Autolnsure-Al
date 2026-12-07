import { useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Bot,
  Camera,
  ClipboardCheck,
  Clock,
  FileSearch,
  History,
  Info,
  Lock,
  Sparkles,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import type { StaffClaimQueueItem } from "@/types/staff";

interface StaffAssignmentRow {
  id: string;
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  assignment_status: string;
  priority: string;
  assigned_at: string;
}

interface StaffClaimDetailData {
  claim: {
    id: string;
    claim_number: string;
    insurance_type?: string;
    claim_type: string;
    internal_status: string;
    customer_status: string;
    accident_type?: string | null;
    accident_description?: string | null;
    accident_city?: string | null;
    accident_state?: string | null;
    customer_estimated_amount_paise: number | null;
    submitted_at: string | null;
    updated_at: string | null;
  };
  customer: {
    id: string;
    display_name: string | null;
  } | null;
  policy: {
    id: string;
    policy_number: string;
    insurer_name: string;
    policy_type: string;
    status: string;
  } | null;
  documents: {
    id: string;
    document_category: string;
    original_filename: string;
    verification_status: string;
    ocr_status?: string;
  }[];
  events: {
    id: string;
    event_type: string;
    previous_status: string | null;
    new_status: string | null;
    actor_type: string;
    description: string | null;
    created_at: string;
  }[];
  notes: {
    id: string;
    author_name?: string | null;
    body: string;
    created_at: string;
  }[];
  assessment?: {
    assessment_reference?: string;
    assessment_status?: string;
    assessment_outcome?: string;
    recommended_assessment_paise?: number | null;
  } | null;
  decision?: {
    decision_reference?: string;
    decision_type?: string;
    decision_status?: string;
    approved_amount_paise?: number | null;
  } | null;
  settlement?: {
    settlement_reference?: string;
    settlement_status?: string;
    net_payable_paise?: number | null;
  } | null;
}

interface MotorMLResultsResponse {
  claim_id: string;
  ml_status: string;
  prediction: {
    predicted_amount_paise: number | null;
    lower_bound_paise?: number | null;
    upper_bound_paise?: number | null;
    confidence_score?: number | null;
    model_version: string | null;
    status: string;
    predicted_at: string | null;
    explanation?: Record<string, unknown> | null;
  } | null;
  fraud_assessment: {
    risk_score: number | null;
    risk_category: string | null;
    model_version: string | null;
    status: string;
  } | null;
  reserve_estimate: {
    estimated_reserve_paise: number | null;
    model_version: string | null;
    status: string;
  } | null;
  disclaimer?: string;
}

interface DecisionQueueResponse {
  items: {
    claim_id: string;
    claim_number: string;
    internal_status: string;
    assessment_reference: string | null;
    assessment_status: string | null;
    document_verification_status: string | null;
    fraud_status: string | null;
    decision_eligibility: string;
    latest_decision_status: string | null;
  }[];
  authority_limit_paise?: number;
}

function formatDateTime(v: string | null | undefined): string {
  if (!v) return "—";
  const d = new Date(v);
  return Number.isNaN(d.getTime()) ? v : d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

function useStaffClaimsList(globalSearch = "") {
  const claimsQuery = useQuery({
    queryKey: ["staff-claims-workflow-list"],
    queryFn: () => apiRequest<StaffClaimQueueItem[]>("/staff/claims"),
  });

  const filtered = useMemo(() => {
    const q = globalSearch.trim().toLowerCase();
    const rows = claimsQuery.data ?? [];
    if (!q) return rows;
    return rows.filter((c) =>
      `${c.claim_reference} ${c.customer_id} ${c.insurance_type} ${c.internal_status}`.toLowerCase().includes(q)
    );
  }, [claimsQuery.data, globalSearch]);

  return { claimsQuery, claims: filtered };
}

/* -------------------------------------------------------------------------- */
/* 1. Assigned Claims                                                         */
/* -------------------------------------------------------------------------- */
export function AssignedClaimsPage({ globalSearch = "" }: { globalSearch?: string }) {
  const location = useLocation();
  const assignQuery = useQuery({
    queryKey: ["staff-my-assignments"],
    queryFn: () => apiRequest<StaffAssignmentRow[]>("/staff/assignments"),
  });
  const { claims } = useStaffClaimsList(globalSearch);
  const claimsById = useMemo(() => new Map(claims.map((c) => [c.id, c])), [claims]);

  const rows = useMemo(() => {
    const q = globalSearch.trim().toLowerCase();
    return (assignQuery.data ?? []).filter((a) => {
      if (!q) return true;
      const clm = claimsById.get(a.claim_id);
      return `${a.claim_reference} ${a.insurance_type} ${a.assignment_status} ${clm?.customer_id ?? ""}`
        .toLowerCase()
        .includes(q);
    });
  }, [assignQuery.data, claimsById, globalSearch]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Assigned Claims</CardTitle>
        <CardDescription>
          Claims directly assigned to your authenticated staff account for review or verification.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {assignQuery.isLoading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Loading assigned claims...</p>
        ) : assignQuery.isError ? (
          <Alert variant="destructive">
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>Unable to load assignments</AlertTitle>
            <AlertDescription>Please refresh or verify your staff permissions.</AlertDescription>
          </Alert>
        ) : rows.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">
            No claims are currently assigned to your queue.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">Claim Ref</th>
                  <th className="py-2 pr-3 font-medium">Category</th>
                  <th className="py-2 pr-3 font-medium">Customer</th>
                  <th className="py-2 pr-3 font-medium">Claim Status</th>
                  <th className="py-2 pr-3 font-medium">Priority</th>
                  <th className="py-2 pr-3 font-medium">Assigned At</th>
                  <th className="py-2 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const clm = claimsById.get(row.claim_id);
                  return (
                    <tr key={row.id} className="border-b last:border-0">
                      <td className="py-2.5 pr-3 font-mono text-xs font-medium">{row.claim_reference}</td>
                      <td className="py-2.5 pr-3 uppercase">{row.insurance_type}</td>
                      <td className="py-2.5 pr-3">{clm?.customer_id ?? "Scoped Customer"}</td>
                      <td className="py-2.5 pr-3">
                        <Badge variant="outline">{clm?.internal_status ?? row.assignment_status}</Badge>
                      </td>
                      <td className="py-2.5 pr-3 capitalize">{row.priority}</td>
                      <td className="py-2.5 pr-3 text-xs text-muted-foreground">
                        {formatDateTime(row.assigned_at)}
                      </td>
                      <td className="py-2.5 text-right">
                        <Button size="sm" variant="outline" asChild>
                          <Link to={`/staff/claims/${row.claim_id}?from=${encodeURIComponent(location.pathname)}`}>
                            View Claim
                          </Link>
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/* 2. Status-Filtered Claim Queue Pages (New, In Review, Pending Info, Done)  */
/* -------------------------------------------------------------------------- */
function FilteredClaimsStagePage({
  title,
  description,
  emptyMessage,
  allowedStatuses,
  globalSearch = "",
  actionLabel = "View Claim",
}: {
  title: string;
  description: string;
  emptyMessage: string;
  allowedStatuses: Set<string>;
  globalSearch?: string;
  actionLabel?: string;
}) {
  const location = useLocation();
  const { claimsQuery, claims } = useStaffClaimsList(globalSearch);
  const rows = useMemo(
    () => claims.filter((c) => allowedStatuses.has(c.internal_status.toLowerCase())),
    [claims, allowedStatuses]
  );

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        {claimsQuery.isLoading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Loading claims...</p>
        ) : claimsQuery.isError ? (
          <Alert variant="destructive">
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>Unable to load claims</AlertTitle>
            <AlertDescription>Check connectivity or your role permissions.</AlertDescription>
          </Alert>
        ) : rows.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">{emptyMessage}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">Claim Ref</th>
                  <th className="py-2 pr-3 font-medium">Insurance Type</th>
                  <th className="py-2 pr-3 font-medium">Customer</th>
                  <th className="py-2 pr-3 font-medium">Workflow Status</th>
                  <th className="py-2 pr-3 text-right font-medium">Claimed</th>
                  <th className="py-2 pr-3 font-medium">Updated</th>
                  <th className="py-2 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.id} className="border-b last:border-0">
                    <td className="py-2.5 pr-3 font-mono text-xs font-medium">{c.claim_reference}</td>
                    <td className="py-2.5 pr-3 uppercase">{c.insurance_type}</td>
                    <td className="py-2.5 pr-3 font-mono text-xs">{c.customer_id.slice(0, 8)}…</td>
                    <td className="py-2.5 pr-3">
                      <Badge variant="outline">{c.internal_status}</Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-right text-xs">
                      {c.customer_estimated_amount_paise != null
                        ? formatPaiseINR(c.customer_estimated_amount_paise)
                        : "—"}
                    </td>
                    <td className="py-2.5 pr-3 text-xs text-muted-foreground">
                      {formatDateTime(c.submitted_at)}
                    </td>
                    <td className="py-2.5 text-right">
                      <Button size="sm" variant="outline" asChild>
                        <Link to={`/staff/claims/${c.id}?from=${encodeURIComponent(location.pathname)}`}>
                          {actionLabel}
                        </Link>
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
  );
}

const NEW_STATUSES = new Set(["submitted", "intake_received"]);
const IN_REVIEW_STATUSES = new Set([
  "under_review",
  "ocr_processing",
  "ocr_completed",
  "ml_processing",
  "ml_assessed",
  "investigating",
  "fraud_investigation",
  "investigation_in_progress",
  "assessment_pending",
  "assessment_in_progress",
  "decision_pending",
]);
const PENDING_INFO_STATUSES = new Set([
  "documents_pending",
  "awaiting_documents",
  "additional_information_required",
  "awaiting_customer_info",
  "info_requested",
]);
const COMPLETED_STATUSES = new Set([
  "approved",
  "partially_approved",
  "rejected",
  "closed_rejected",
  "settled",
  "paid",
  "closed_settled",
  "closed",
]);

export function NewClaimsPage({ globalSearch = "" }: { globalSearch?: string }) {
  return (
    <FilteredClaimsStagePage
      title="New Claims"
      description="Newly submitted claims awaiting initial triage, document verification, and assignment."
      emptyMessage="No newly submitted claims are awaiting initial processing."
      allowedStatuses={NEW_STATUSES}
      globalSearch={globalSearch}
    />
  );
}

export function InReviewClaimsPage({ globalSearch = "" }: { globalSearch?: string }) {
  return (
    <FilteredClaimsStagePage
      title="Claims In Review"
      description="Active claims undergoing OCR, ML assessment, fraud investigation, or officer evaluation (completed claims excluded)."
      emptyMessage="No claims are currently in active review."
      allowedStatuses={IN_REVIEW_STATUSES}
      globalSearch={globalSearch}
    />
  );
}

export function PendingInformationPage({ globalSearch = "" }: { globalSearch?: string }) {
  return (
    <FilteredClaimsStagePage
      title="Pending Information"
      description="Claims paused while awaiting customer documents or additional information."
      emptyMessage="No claims are currently awaiting customer information."
      allowedStatuses={PENDING_INFO_STATUSES}
      globalSearch={globalSearch}
      actionLabel="Follow Up"
    />
  );
}

export function CompletedClaimsPage({ globalSearch = "" }: { globalSearch?: string }) {
  return (
    <FilteredClaimsStagePage
      title="Completed Claims"
      description="Claims with a recorded decision or final settlement (approved claims remain distinct from settled payouts)."
      emptyMessage="No completed claims found."
      allowedStatuses={COMPLETED_STATUSES}
      globalSearch={globalSearch}
      actionLabel="View History"
    />
  );
}

/* -------------------------------------------------------------------------- */
/* 3. AI Claim Assessment, Prediction, Damage Assessment, Explanation         */
/* -------------------------------------------------------------------------- */
function MotorClaimSelector({
  claims,
  selectedId,
  onSelect,
}: {
  claims: StaffClaimQueueItem[];
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  if (claims.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor="staff-ai-claim-select" className="text-xs font-medium text-muted-foreground">
        Select Claim:
      </label>
      <select
        id="staff-ai-claim-select"
        className="h-9 rounded-md border bg-background px-3 text-sm"
        value={selectedId}
        onChange={(e) => onSelect(e.target.value)}
      >
        {claims.map((c) => (
          <option key={c.id} value={c.id}>
            {c.claim_reference} ({c.insurance_type.toUpperCase()} — {c.internal_status})
          </option>
        ))}
      </select>
    </div>
  );
}

function useSelectedMotorClaim(globalSearch = "") {
  const { claimsQuery, claims } = useStaffClaimsList(globalSearch);
  const motorClaims = useMemo(
    () => claims.filter((c) => c.insurance_type === "motor"),
    [claims]
  );
  const [manualId, setManualId] = useState("");
  const selectedId = manualId && motorClaims.some((c) => c.id === manualId)
    ? manualId
    : (motorClaims[0]?.id ?? "");

  const mlQuery = useQuery({
    queryKey: ["staff-motor-ml-results", selectedId],
    queryFn: () => apiRequest<MotorMLResultsResponse>(`/motor/claims/${selectedId}/ml-results`),
    enabled: Boolean(selectedId),
  });

  const detailQuery = useQuery({
    queryKey: ["staff-claim-detail-for-ai", selectedId],
    queryFn: () => apiRequest<StaffClaimDetailData>(`/staff/claims/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  return {
    claimsQuery,
    motorClaims,
    selectedId,
    setSelectedId: setManualId,
    mlQuery,
    detailQuery,
  };
}

export function AIClaimAssessmentPage({ globalSearch = "" }: { globalSearch?: string }) {
  const { claimsQuery, motorClaims, selectedId, setSelectedId, mlQuery, detailQuery } =
    useSelectedMotorClaim(globalSearch);
  const ml = mlQuery.data;
  const detail = detailQuery.data;

  return (
    <div className="space-y-4">
      <Alert>
        <Bot className="h-4 w-4" />
        <AlertTitle>Advisory AI Assessment Notice</AlertTitle>
        <AlertDescription>
          AI assessment outputs are strictly advisory decision-support signals and never approve or reject claims autonomously.
        </AlertDescription>
      </Alert>
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3 sm:flex-row">
          <div>
            <CardTitle>AI Claim Assessment</CardTitle>
            <CardDescription>Execution state, document verification readiness, and model metadata.</CardDescription>
          </div>
          <MotorClaimSelector claims={motorClaims} selectedId={selectedId} onSelect={setSelectedId} />
        </CardHeader>
        <CardContent>
          {claimsQuery.isLoading || mlQuery.isLoading ? (
            <p className="py-8 text-center text-sm text-muted-foreground">Loading AI assessment data...</p>
          ) : !selectedId ? (
            <p className="py-8 text-center text-sm text-muted-foreground">No Motor claims available for AI assessment.</p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">ML Execution State</p>
                <p className="mt-1 font-semibold">{ml?.ml_status ?? "Unavailable"}</p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Verified Documents</p>
                <p className="mt-1 font-semibold">
                  {(detail?.documents ?? []).filter((d) => d.verification_status === "verified").length} /{" "}
                  {(detail?.documents ?? []).length}
                </p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Prediction Model Version</p>
                <p className="mt-1 font-mono text-xs">{ml?.prediction?.model_version ?? "—"}</p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Assessment Timestamp</p>
                <p className="mt-1 text-xs">{formatDateTime(ml?.prediction?.predicted_at)}</p>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export function ClaimAmountPredictionPage({ globalSearch = "" }: { globalSearch?: string }) {
  const { claimsQuery, motorClaims, selectedId, setSelectedId, mlQuery, detailQuery } =
    useSelectedMotorClaim(globalSearch);
  const pred = mlQuery.data?.prediction;
  const detail = detailQuery.data;

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3 sm:flex-row">
        <div>
          <CardTitle>Claim Amount Prediction</CardTitle>
          <CardDescription>
            Advisory ML claim severity estimate compared against customer-claimed, assessed, and authorised amounts.
          </CardDescription>
        </div>
        <MotorClaimSelector claims={motorClaims} selectedId={selectedId} onSelect={setSelectedId} />
      </CardHeader>
      <CardContent>
        {claimsQuery.isLoading || mlQuery.isLoading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Loading prediction results...</p>
        ) : !pred ? (
          <p className="py-8 text-center text-sm text-muted-foreground">
            No ML claim amount prediction has been recorded for this claim yet.
          </p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border p-3">
              <p className="text-xs text-muted-foreground">AI Predicted Amount (Advisory)</p>
              <p className="mt-1 text-lg font-bold">
                {pred.predicted_amount_paise != null ? formatPaiseINR(pred.predicted_amount_paise) : "—"}
              </p>
              <p className="text-[11px] text-muted-foreground">Status: {pred.status}</p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-muted-foreground">Customer Claimed Amount</p>
              <p className="mt-1 text-lg font-semibold">
                {detail?.claim.customer_estimated_amount_paise != null
                  ? formatPaiseINR(detail.claim.customer_estimated_amount_paise)
                  : "—"}
              </p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-muted-foreground">Assessed / Authorised Amount</p>
              <p className="mt-1 text-sm font-medium">
                Assessed:{" "}
                {detail?.assessment?.recommended_assessment_paise != null
                  ? formatPaiseINR(detail.assessment.recommended_assessment_paise)
                  : "—"}{" "}
                · Approved:{" "}
                {detail?.decision?.approved_amount_paise != null
                  ? formatPaiseINR(detail.decision.approved_amount_paise)
                  : "—"}
              </p>
            </div>
            <div className="rounded-md border p-3">
              <p className="text-xs text-muted-foreground">Model Version &amp; Timestamp</p>
              <p className="mt-1 font-mono text-xs">{pred.model_version ?? "—"}</p>
              <p className="text-xs text-muted-foreground">{formatDateTime(pred.predicted_at)}</p>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function DamageAssessmentPage({ globalSearch = "" }: { globalSearch?: string }) {
  const { claimsQuery, motorClaims, selectedId, setSelectedId, detailQuery } =
    useSelectedMotorClaim(globalSearch);
  const detail = detailQuery.data;
  const docs = detail?.documents ?? [];

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3 sm:flex-row">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Camera className="h-4 w-4 text-primary" />
            Damage Assessment
          </CardTitle>
          <CardDescription>
            Uploaded inspection photos, claim documents, and recorded officer assessment findings.
          </CardDescription>
        </div>
        <MotorClaimSelector claims={motorClaims} selectedId={selectedId} onSelect={setSelectedId} />
      </CardHeader>
      <CardContent className="space-y-4">
        {claimsQuery.isLoading || detailQuery.isLoading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Loading damage evidence...</p>
        ) : !detail ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Select a Motor claim to inspect evidence.</p>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Accident Type</p>
                <p className="mt-1 font-medium">{detail.claim.accident_type ?? "—"}</p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Assessment Status</p>
                <p className="mt-1 font-medium">{detail.assessment?.assessment_status ?? "Not started"}</p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Evidence Documents</p>
                <p className="mt-1 font-medium">{docs.length} file(s)</p>
              </div>
            </div>
            {docs.length === 0 ? (
              <p className="text-sm text-muted-foreground">No damage photographs or inspection documents uploaded yet.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {docs.map((d) => (
                  <li key={d.id} className="flex items-center justify-between rounded-md border px-3 py-2">
                    <span>
                      <span className="font-medium">{d.original_filename}</span>{" "}
                      <span className="text-xs text-muted-foreground">({d.document_category})</span>
                    </span>
                    <Badge variant="outline">{d.verification_status}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

export function EstimationExplanationPage({ globalSearch = "" }: { globalSearch?: string }) {
  const { claimsQuery, motorClaims, selectedId, setSelectedId, mlQuery, detailQuery } =
    useSelectedMotorClaim(globalSearch);
  const pred = mlQuery.data?.prediction;
  const detail = detailQuery.data;

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3 sm:flex-row">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            Estimation Explanation
          </CardTitle>
          <CardDescription>
            Transparent comparison of estimation inputs, model version, and explainability availability.
          </CardDescription>
        </div>
        <MotorClaimSelector claims={motorClaims} selectedId={selectedId} onSelect={setSelectedId} />
      </CardHeader>
      <CardContent className="space-y-4">
        {claimsQuery.isLoading || mlQuery.isLoading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Loading explanation...</p>
        ) : !pred ? (
          <p className="py-8 text-center text-sm text-muted-foreground">No prediction record found for this claim.</p>
        ) : (
          <>
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Customer Reported Amount</p>
                <p className="mt-1 font-semibold">
                  {detail?.claim.customer_estimated_amount_paise != null
                    ? formatPaiseINR(detail.claim.customer_estimated_amount_paise)
                    : "—"}
                </p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Model Predicted Amount</p>
                <p className="mt-1 font-semibold">
                  {pred.predicted_amount_paise != null ? formatPaiseINR(pred.predicted_amount_paise) : "—"}
                </p>
              </div>
              <div className="rounded-md border p-3">
                <p className="text-xs text-muted-foreground">Model Version</p>
                <p className="mt-1 font-mono text-xs">{pred.model_version ?? "—"}</p>
              </div>
            </div>
            {pred.explanation && Object.keys(pred.explanation).length > 0 ? (
              <pre className="overflow-x-auto rounded-md border bg-muted/40 p-3 text-xs">
                {JSON.stringify(pred.explanation, null, 2)}
              </pre>
            ) : (
              <Alert>
                <Info className="h-4 w-4" />
                <AlertTitle>Feature Attribution Unavailable</AlertTitle>
                <AlertDescription>
                  No structured explainability breakdown was returned for this prediction run. Advisory estimates must be verified against repair invoices and policy coverage.
                </AlertDescription>
              </Alert>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/* 4. Claim Decision Queue & Claim History                                    */
/* -------------------------------------------------------------------------- */
export function ClaimDecisionQueuePage({
  canDecide,
  globalSearch = "",
}: {
  canDecide: boolean;
  globalSearch?: string;
}) {
  const location = useLocation();
  const queueQuery = useQuery({
    queryKey: ["staff-motor-decision-queue"],
    queryFn: () => apiRequest<DecisionQueueResponse>("/staff/motor/decisions"),
    enabled: canDecide,
  });

  if (!canDecide) {
    return (
      <Alert variant="destructive">
        <Lock className="h-4 w-4" />
        <AlertTitle>403 — Decision Authority Required</AlertTitle>
        <AlertDescription>
          Your staff role does not hold `claims.decide` permission to access the Claim Decision Queue.
        </AlertDescription>
      </Alert>
    );
  }

  const items = (queueQuery.data?.items ?? []).filter((item) => {
    const q = globalSearch.trim().toLowerCase();
    return !q || `${item.claim_number} ${item.internal_status} ${item.decision_eligibility}`.toLowerCase().includes(q);
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <ClipboardCheck className="h-4 w-4 text-primary" />
          Claim Decision Queue
        </CardTitle>
        <CardDescription>
          Claims awaiting an authorised reviewer decision. Authority limit:{" "}
          {queueQuery.data?.authority_limit_paise != null
            ? formatPaiseINR(queueQuery.data.authority_limit_paise)
            : "Per delegated profile"}
          .
        </CardDescription>
      </CardHeader>
      <CardContent>
        {queueQuery.isLoading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Loading decision queue...</p>
        ) : items.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">No claims awaiting decision.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="py-2 pr-3 font-medium">Claim Ref</th>
                  <th className="py-2 pr-3 font-medium">Claim Status</th>
                  <th className="py-2 pr-3 font-medium">Assessment</th>
                  <th className="py-2 pr-3 font-medium">Documents</th>
                  <th className="py-2 pr-3 font-medium">Eligibility</th>
                  <th className="py-2 text-right font-medium">Action</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.claim_id} className="border-b last:border-0">
                    <td className="py-2.5 pr-3 font-mono text-xs font-medium">{item.claim_number}</td>
                    <td className="py-2.5 pr-3">
                      <Badge variant="outline">{item.internal_status}</Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-xs">{item.assessment_status ?? "—"}</td>
                    <td className="py-2.5 pr-3 text-xs">{item.document_verification_status ?? "—"}</td>
                    <td className="py-2.5 pr-3 text-xs">{item.decision_eligibility}</td>
                    <td className="py-2.5 text-right">
                      <Button size="sm" variant="outline" asChild>
                        <Link to={`/staff/claims/${item.claim_id}?from=${encodeURIComponent(location.pathname)}`}>
                          Review Decision
                        </Link>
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
  );
}

export function ClaimHistoryPage({ globalSearch = "" }: { globalSearch?: string }) {
  const { claimsQuery, claims } = useStaffClaimsList(globalSearch);
  const [selectedId, setSelectedId] = useState("");
  const activeId = selectedId && claims.some((c) => c.id === selectedId) ? selectedId : (claims[0]?.id ?? "");

  const detailQuery = useQuery({
    queryKey: ["staff-claim-history-detail", activeId],
    queryFn: () => apiRequest<StaffClaimDetailData>(`/staff/claims/${activeId}`),
    enabled: Boolean(activeId),
  });

  const events = detailQuery.data?.events ?? [];

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3 sm:flex-row">
        <div>
          <CardTitle className="flex items-center gap-2">
            <History className="h-4 w-4 text-primary" />
            Claim History
          </CardTitle>
          <CardDescription>Chronological workflow events, status transitions, and actor records.</CardDescription>
        </div>
        {claims.length > 0 && (
          <select
            aria-label="Select claim for history"
            className="h-9 rounded-md border bg-background px-3 text-sm"
            value={activeId}
            onChange={(e) => setSelectedId(e.target.value)}
          >
            {claims.map((c) => (
              <option key={c.id} value={c.id}>
                {c.claim_reference} ({c.internal_status})
              </option>
            ))}
          </select>
        )}
      </CardHeader>
      <CardContent>
        {claimsQuery.isLoading || detailQuery.isLoading ? (
          <p className="py-8 text-center text-sm text-muted-foreground">Loading chronological history...</p>
        ) : events.length === 0 ? (
          <p className="py-8 text-center text-sm text-muted-foreground">No historical workflow events recorded.</p>
        ) : (
          <div className="space-y-3">
            {events.map((ev) => (
              <div key={ev.id} className="rounded-md border p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold">{ev.event_type}</span>
                  <span className="text-xs text-muted-foreground">{formatDateTime(ev.created_at)}</span>
                </div>
                {(ev.previous_status || ev.new_status) && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    Transition: {ev.previous_status ?? "—"} → {ev.new_status ?? "—"} · Actor: {ev.actor_type}
                  </p>
                )}
                {ev.description && <p className="mt-1 text-xs">{ev.description}</p>}
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/* 5. Dynamic Staff Claim Detail Page (/staff/claims/:claimId)                */
/* -------------------------------------------------------------------------- */
export function StaffClaimDetailPage() {
  const { claimId } = useParams<{ claimId: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const fromPath = searchParams.get("from") || "/staff/claims";

  const detailQuery = useQuery({
    queryKey: ["staff-claim-detail", claimId],
    queryFn: () => apiRequest<StaffClaimDetailData>(`/staff/claims/${claimId}`),
    enabled: Boolean(claimId),
  });

  if (!claimId) {
    return (
      <Alert variant="destructive">
        <AlertTriangle className="h-4 w-4" />
        <AlertTitle>Invalid Claim Identifier</AlertTitle>
        <AlertDescription>No claim ID was provided in the URL.</AlertDescription>
      </Alert>
    );
  }

  if (detailQuery.isLoading) {
    return <p className="py-12 text-center text-sm text-muted-foreground">Loading claim workspace...</p>;
  }

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className="space-y-4">
        <Button variant="outline" size="sm" onClick={() => navigate(fromPath)}>
          <ArrowLeft className="mr-1.5 h-4 w-4" />
          Back to List
        </Button>
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Claim Not Found or Access Denied</AlertTitle>
          <AlertDescription>
            The requested claim could not be retrieved for your role.
          </AlertDescription>
        </Alert>
      </div>
    );
  }

  const { claim, customer, policy, documents, events } = detailQuery.data;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button variant="outline" size="sm" onClick={() => navigate(fromPath)}>
          <ArrowLeft className="mr-1.5 h-4 w-4" />
          Back to Queue
        </Button>
        <Badge variant="outline">{claim.internal_status}</Badge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="font-mono text-base">{claim.claim_number}</CardTitle>
          <CardDescription>
            {customer?.display_name ?? "Customer"} · Policy: {policy?.policy_number ?? "—"} (
            {policy?.insurer_name ?? "—"})
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm sm:grid-cols-3">
          <div>
            <p className="text-xs text-muted-foreground">Claim Type</p>
            <p className="font-medium">{claim.claim_type}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Customer Reported Amount</p>
            <p className="font-medium">
              {claim.customer_estimated_amount_paise != null
                ? formatPaiseINR(claim.customer_estimated_amount_paise)
                : "—"}
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Submitted</p>
            <p className="text-xs">{formatDateTime(claim.submitted_at)}</p>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileSearch className="h-4 w-4" />
              Documents ({documents.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {documents.length === 0 ? (
              <p className="text-sm text-muted-foreground">No documents uploaded.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {documents.map((d) => (
                  <li key={d.id} className="flex items-center justify-between rounded-md border px-3 py-2">
                    <span className="truncate">{d.original_filename}</span>
                    <Badge variant="outline">{d.verification_status}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Clock className="h-4 w-4" />
              Workflow Events ({events.length})
            </CardTitle>
          </CardHeader>
          <CardContent>
            {events.length === 0 ? (
              <p className="text-sm text-muted-foreground">No events recorded.</p>
            ) : (
              <ul className="space-y-2 text-xs">
                {events.map((ev) => (
                  <li key={ev.id} className="rounded-md border p-2">
                    <div className="flex justify-between font-semibold">
                      <span>{ev.event_type}</span>
                      <span className="text-muted-foreground">{formatDateTime(ev.created_at)}</span>
                    </div>
                    {ev.description && <p className="mt-1 text-muted-foreground">{ev.description}</p>}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 6. Staff Assigned Operational Exceptions Panel                             */
/* -------------------------------------------------------------------------- */
export function StaffAssignedExceptionsPanel() {
  const [resTextById, setResTextById] = useState<Record<string, string>>({});
  const myExcQuery = useQuery({
    queryKey: ["staff-my-exceptions"],
    queryFn: () =>
      apiRequest<{
        items: {
          id: string;
          exception_reference: string;
          claim_reference: string | null;
          title: string;
          severity: string;
          exception_status: string;
        }[];
      }>("/staff/exceptions/my"),
  });

  const handleAck = async (id: string) => {
    await apiRequest(`/staff/exceptions/${id}/acknowledge`, { method: "POST" });
    void myExcQuery.refetch();
  };

  const handleResolve = async (id: string) => {
    const text = (resTextById[id] ?? "").trim();
    if (text.length < 5) return;
    await apiRequest(`/staff/exceptions/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ resolution_summary: text }),
    });
    void myExcQuery.refetch();
  };

  const items = myExcQuery.data?.items ?? [];
  if (myExcQuery.isLoading || myExcQuery.isError || items.length === 0) {
    return null;
  }

  return (
    <Card className="mt-6">
      <CardHeader>
        <CardTitle className="text-base">Assigned Operational Exceptions ({items.length})</CardTitle>
        <CardDescription>
          Exceptions assigned to your account. Resolving an operational exception does not alter claim decisions.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {items.map((ex) => (
          <div key={ex.id} className="space-y-2 rounded-md border p-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-xs font-semibold">
                {ex.exception_reference} · {ex.title}
              </span>
              <div className="flex items-center gap-1.5">
                <Badge variant="outline">{ex.severity}</Badge>
                <Badge variant="secondary">{ex.exception_status}</Badge>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {ex.exception_status === "ASSIGNED" && (
                <Button size="sm" variant="outline" onClick={() => void handleAck(ex.id)}>
                  Acknowledge
                </Button>
              )}
              {ex.exception_status !== "RESOLVED" && ex.exception_status !== "CLOSED" && (
                <>
                  <input
                    type="text"
                    placeholder="Resolution summary (min 5 chars)..."
                    className="h-8 flex-1 rounded-md border bg-background px-2 text-xs"
                    value={resTextById[ex.id] ?? ""}
                    onChange={(e) =>
                      setResTextById((prev) => ({ ...prev, [ex.id]: e.target.value }))
                    }
                  />
                  <Button
                    size="sm"
                    disabled={(resTextById[ex.id] ?? "").trim().length < 5}
                    onClick={() => void handleResolve(ex.id)}
                  >
                    Submit Resolution
                  </Button>
                </>
              )}
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
