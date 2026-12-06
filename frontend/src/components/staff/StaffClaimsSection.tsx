import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ShieldAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import { AuthorisedClaimDecisionsPanel } from "@/components/staff/AuthorisedClaimDecisionsPanel";
import { MotorClaimAssessmentWorkspace } from "@/components/staff/MotorClaimAssessmentWorkspace";
import { MotorClaimMLPanel } from "@/components/staff/MotorClaimMLPanel";
import type { StaffClaimDetail, StaffClaimQueueItem } from "@/types/staff";

export function StaffClaimsSection({
  globalSearch,
  canDecide,
}: {
  globalSearch: string;
  canDecide: boolean;
}) {
  const queryClient = useQueryClient();
  const [insuranceLine, setInsuranceLine] = useState<"motor" | "health" | "life">("motor");
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedClaimId, setSelectedClaimId] = useState<string | null>(null);
  const [decisionReason, setDecisionReason] = useState("");
  const [approvedAmountInr, setApprovedAmountInr] = useState("");
  const [noteText, setNoteText] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const claimsQuery = useQuery({
    queryKey: ["staff-claims-list", insuranceLine, statusFilter, globalSearch],
    queryFn: () => {
      const params = new URLSearchParams({ insurance_type: insuranceLine });
      if (statusFilter) params.set("status", statusFilter);
      if (globalSearch.trim()) params.set("search", globalSearch.trim());
      return apiRequest<StaffClaimQueueItem[]>(`/staff/claims?${params.toString()}`);
    },
  });

  const detailQuery = useQuery({
    queryKey: ["staff-claim-detail", insuranceLine, selectedClaimId],
    queryFn: () =>
      apiRequest<StaffClaimDetail>(
        `/staff/claims/${selectedClaimId}?insurance_type=${insuranceLine}`
      ),
    enabled: Boolean(selectedClaimId),
  });

  const decisionMutation = useMutation({
    mutationFn: ({
      claimId,
      decision,
    }: {
      claimId: string;
      decision: "approved" | "rejected" | "additional_info_required";
    }) => {
      const parsedInr = Number(approvedAmountInr);
      const approved_amount_paise =
        decision === "approved" && Number.isFinite(parsedInr) && parsedInr > 0
          ? Math.round(parsedInr * 100)
          : undefined;
      return apiRequest(`/staff/claims/${claimId}/decision`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reason:
            decisionReason.trim().length >= 5
              ? decisionReason.trim()
              : `Human ${decision.replace(/_/g, " ")} recorded by authorized officer.`,
          approved_amount_paise,
          insurance_type: insuranceLine,
        }),
      });
    },
    onSuccess: () => {
      setDecisionReason("");
      setApprovedAmountInr("");
      setFeedback("Human claim decision recorded and audited.");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-claims-list"] });
      void queryClient.invalidateQueries({ queryKey: ["staff-claim-detail", insuranceLine, selectedClaimId] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to record decision.");
    },
  });

  const noteMutation = useMutation({
    mutationFn: (claimId: string) =>
      apiRequest(`/staff/claims/${claimId}/notes`, {
        method: "POST",
        body: JSON.stringify({ note_text: noteText, visibility: "staff_only" }),
      }),
    onSuccess: () => {
      setNoteText("");
      setFeedback("Internal claim note added.");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-claim-detail", insuranceLine, selectedClaimId] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to save note.");
    },
  });

  return (
    <div className="space-y-6">
      <Alert>
        <ShieldAlert className="h-4 w-4" />
        <AlertTitle>Human Decision Authority</AlertTitle>
        <AlertDescription>
          AI claim predictions and fraud risk scores are strictly advisory. Authorized Claims
          Officers retain full authority for claim approvals, rejections, and information requests.
        </AlertDescription>
      </Alert>

      {feedback && (
        <Alert>
          <CheckCircle2 className="h-4 w-4" />
          <AlertDescription>{feedback}</AlertDescription>
        </Alert>
      )}
      {errorMsg && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{errorMsg}</AlertDescription>
        </Alert>
      )}

      {/* Insurance Line Tabs + Filter */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2" role="tablist" aria-label="Claim Insurance Lines">
          {(["motor", "health", "life"] as const).map((line) => (
            <Button
              key={line}
              role="tab"
              aria-selected={insuranceLine === line}
              variant={insuranceLine === line ? "default" : "outline"}
              size="sm"
              onClick={() => {
                setInsuranceLine(line);
                setSelectedClaimId(null);
              }}
            >
              {line.charAt(0).toUpperCase() + line.slice(1)} Claims
            </Button>
          ))}
        </div>

        <select
          aria-label="Filter claims by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-9 rounded-md border bg-background px-3 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="submitted">Submitted</option>
          <option value="under_review">Under Review</option>
          <option value="additional_info_required">Additional Info Required</option>
          <option value="approved">Approved</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>

      {/* Claims Queue & Detail Split */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">
              {insuranceLine.toUpperCase()} Claims Queue
            </CardTitle>
            <CardDescription>Select a claim to inspect evidence and record decisions</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {claimsQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading claims...</p>
            ) : claimsQuery.isError ? (
              <p className="text-sm text-destructive">Failed to load claims queue.</p>
            ) : (claimsQuery.data ?? []).length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No {insuranceLine} claims found.
              </p>
            ) : (
              (claimsQuery.data ?? []).map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setSelectedClaimId(c.id)}
                  className={`flex w-full items-center justify-between rounded-md border p-3 text-left text-sm transition-colors hover:bg-muted/50 ${
                    selectedClaimId === c.id ? "border-primary bg-primary/5" : ""
                  }`}
                >
                  <div>
                    <p className="font-mono text-xs font-semibold">{c.claim_reference}</p>
                    <p className="text-xs text-muted-foreground">
                      {c.accident_type} • Est.{" "}
                      {c.customer_estimated_amount_paise
                        ? formatPaiseINR(c.customer_estimated_amount_paise)
                        : "N/A"}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {c.fraud_review_flagged && <Badge variant="destructive">Risk Flag</Badge>}
                    <Badge variant="secondary">{c.internal_status}</Badge>
                  </div>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Claim Detail &amp; Decision</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {!selectedClaimId ? (
              <p className="text-sm text-muted-foreground">
                Select a claim from the queue to inspect policy, evidence, AI advisory estimates,
                and audit history.
              </p>
            ) : detailQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading claim details...</p>
            ) : detailQuery.data ? (
              <>
                <div className="space-y-1 border-b pb-3">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-sm font-bold">
                      {detailQuery.data.claim_reference}
                    </span>
                    <Badge>{detailQuery.data.internal_status}</Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Customer: {detailQuery.data.customer_name ?? detailQuery.data.customer_id} •
                    Policy: {detailQuery.data.policy_number_masked ?? detailQuery.data.policy_id}
                  </p>
                </div>

                {/* Domain-specific summary */}
                <div className="rounded-md bg-muted/40 p-3 text-xs space-y-1">
                  <p className="font-semibold uppercase text-muted-foreground">
                    {detailQuery.data.insurance_type} Details
                  </p>
                  {Object.entries(detailQuery.data.summary_details).map(([k, v]) => (
                    <p key={k}>
                      <span className="font-medium">{k.replace(/_/g, " ")}:</span>{" "}
                      {v !== null && v !== undefined ? String(v) : "N/A"}
                    </p>
                  ))}
                </div>

                {detailQuery.data.insurance_type === "motor" && (
                  <>
                    <MotorClaimMLPanel claimId={detailQuery.data.id} />
                    <MotorClaimAssessmentWorkspace claimId={detailQuery.data.id} />
                    {canDecide && <AuthorisedClaimDecisionsPanel selectedClaimId={detailQuery.data.id} />}
                  </>
                )}

                {detailQuery.data.advisory_ai_estimate && (
                  <div className="rounded-md border border-primary/20 bg-primary/5 p-3 text-xs">
                    <p className="font-semibold">Advisory AI Estimate (Non-binding)</p>
                    <p>
                      Predicted:{" "}
                      {typeof detailQuery.data.advisory_ai_estimate.predicted_amount_paise === "number"
                        ? formatPaiseINR(
                            detailQuery.data.advisory_ai_estimate.predicted_amount_paise
                          )
                        : "Unavailable"}
                    </p>
                  </div>
                )}

                {/* Documents */}
                <div className="space-y-1">
                  <p className="text-xs font-semibold uppercase text-muted-foreground">
                    Supporting Documents ({detailQuery.data.documents.length})
                  </p>
                  {detailQuery.data.documents.map((d) => (
                    <div key={d.id} className="flex items-center justify-between rounded border px-2 py-1 text-xs">
                      <span className="truncate">{d.filename}</span>
                      <Badge variant="outline">{d.verification_status ?? d.ocr_status ?? "pending"}</Badge>
                    </div>
                  ))}
                </div>

                {/* Human Decision Controls */}
                {canDecide && (
                  <div className="space-y-2 border-t pt-3">
                    <Label htmlFor="claim-decision-reason">Human Decision Reason</Label>
                    <Input
                      id="claim-decision-reason"
                      value={decisionReason}
                      onChange={(e) => setDecisionReason(e.target.value)}
                      placeholder="Documented reason for decision..."
                    />
                    <Label htmlFor="claim-approved-inr">Approved Amount (INR, optional)</Label>
                    <Input
                      id="claim-approved-inr"
                      type="number"
                      value={approvedAmountInr}
                      onChange={(e) => setApprovedAmountInr(e.target.value)}
                      placeholder="e.g. 25000"
                    />
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button
                        size="sm"
                        disabled={decisionMutation.isPending}
                        onClick={() =>
                          decisionMutation.mutate({
                            claimId: detailQuery.data.id,
                            decision: "approved",
                          })
                        }
                      >
                        Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={decisionMutation.isPending}
                        onClick={() =>
                          decisionMutation.mutate({
                            claimId: detailQuery.data.id,
                            decision: "additional_info_required",
                          })
                        }
                      >
                        Request Info
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={decisionMutation.isPending}
                        onClick={() =>
                          decisionMutation.mutate({
                            claimId: detailQuery.data.id,
                            decision: "rejected",
                          })
                        }
                      >
                        Reject
                      </Button>
                    </div>
                  </div>
                )}

                {/* Internal Notes */}
                <div className="space-y-2 border-t pt-3">
                  <Label htmlFor="claim-internal-note">Internal Staff Note</Label>
                  <div className="flex gap-2">
                    <Input
                      id="claim-internal-note"
                      value={noteText}
                      onChange={(e) => setNoteText(e.target.value)}
                      placeholder="Add internal review note..."
                    />
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={noteMutation.isPending || noteText.trim().length < 2}
                      onClick={() => noteMutation.mutate(detailQuery.data.id)}
                    >
                      Save Note
                    </Button>
                  </div>
                  {detailQuery.data.notes.map((n) => (
                    <p key={n.id} className="rounded bg-muted/40 p-2 text-xs">
                      {n.note_text}
                    </p>
                  ))}
                </div>
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
