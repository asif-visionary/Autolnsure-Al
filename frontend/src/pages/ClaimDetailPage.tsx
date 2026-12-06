import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  Scale,
  ShieldAlert,
} from "lucide-react";
import { z } from "zod";
import { AppShell } from "@/components/AppShell";
import { ClaimIntelligenceSection } from "@/components/claims/ClaimIntelligenceSection";
import { ClaimTrackingCard } from "@/components/claims/ClaimTrackingCard";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR, formatShortDate } from "@/lib/formatters";
import { claimCorrectionSchema, claimInfoResponseSchema, claimWithdrawSchema } from "@/lib/validators";
import type {
  ClaimAssessmentItem,
  ClaimDecisionItem,
  ClaimDetailResponse,
  ClaimEventItem,
  ClaimInfoRequestItem,
  ClaimSettlementItem,
} from "@/types/claims";

type InfoRespValues = z.infer<typeof claimInfoResponseSchema>;
type CorrectionValues = z.infer<typeof claimCorrectionSchema>;
type WithdrawValues = z.infer<typeof claimWithdrawSchema>;

export function ClaimDetailPage() {
  const { claimId } = useParams<{ claimId: string }>();
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [activeRequestId, setActiveRequestId] = useState<string | null>(null);

  const detailQuery = useQuery({
    queryKey: ["customer-claim-detail", userScope, claimId],
    queryFn: () => apiRequest<ClaimDetailResponse>(`/customer/claims/${claimId}`),
    enabled: Boolean(session && claimId),
  });

  const timelineQuery = useQuery({
    queryKey: ["customer-claim-timeline", userScope, claimId],
    queryFn: () => apiRequest<ClaimEventItem[]>(`/customer/claims/${claimId}/timeline`),
    enabled: Boolean(session && claimId),
  });

  const infoRequestsQuery = useQuery({
    queryKey: ["customer-claim-info", userScope, claimId],
    queryFn: () =>
      apiRequest<ClaimInfoRequestItem[]>(`/customer/claims/${claimId}/information-requests`),
    enabled: Boolean(session && claimId),
  });

  const assessmentsQuery = useQuery({
    queryKey: ["customer-claim-assessments", userScope, claimId],
    queryFn: () => apiRequest<ClaimAssessmentItem[]>(`/customer/claims/${claimId}/assessments`),
    enabled: Boolean(session && claimId),
  });

  const decisionQuery = useQuery({
    queryKey: ["customer-claim-decision", userScope, claimId],
    queryFn: () => apiRequest<ClaimDecisionItem[]>(`/customer/claims/${claimId}/decision`),
    enabled: Boolean(session && claimId),
  });

  const settlementQuery = useQuery({
    queryKey: ["customer-claim-settlement", userScope, claimId],
    queryFn: () => apiRequest<ClaimSettlementItem[]>(`/customer/claims/${claimId}/settlement`),
    enabled: Boolean(session && claimId),
  });

  const infoForm = useForm<InfoRespValues>({ resolver: zodResolver(claimInfoResponseSchema) });
  const corrForm = useForm<CorrectionValues>({
    resolver: zodResolver(claimCorrectionSchema),
    defaultValues: { fieldKey: "accident_city", proposedValue: "", explanation: "" },
  });
  const withdrawForm = useForm<WithdrawValues>({ resolver: zodResolver(claimWithdrawSchema) });

  const infoMutation = useMutation({
    mutationFn: ({ requestId, text }: { requestId: string; text: string }) =>
      apiRequest(`/customer/claims/${claimId}/information-requests/${requestId}/responses`, {
        method: "POST",
        body: JSON.stringify({ response_text: text, attached_document_ids: [] }),
      }),
    onSuccess: async () => {
      setActionErr(null);
      setActionMsg("Response submitted cleanly for review.");
      setActiveRequestId(null);
      infoForm.reset();
      await queryClient.invalidateQueries({ queryKey: ["customer-claim-info", userScope, claimId] });
      await queryClient.invalidateQueries({ queryKey: ["customer-claim-detail", userScope, claimId] });
      await queryClient.invalidateQueries({ queryKey: ["customer-claim-timeline", userScope, claimId] });
    },
    onError: (err) => {
      setActionErr(err instanceof ApiClientError ? err.message : "Could not submit response.");
    },
  });

  const corrMutation = useMutation({
    mutationFn: (vals: CorrectionValues) =>
      apiRequest(`/customer/claims/${claimId}/correction-requests`, {
        method: "POST",
        body: JSON.stringify({
          requested_changes: { [vals.fieldKey]: vals.proposedValue },
          explanation: vals.explanation,
        }),
      }),
    onSuccess: async () => {
      setActionErr(null);
      setActionMsg("Claim correction request submitted cleanly for authorized review.");
      corrForm.reset();
      await queryClient.invalidateQueries({ queryKey: ["customer-claim-timeline", userScope, claimId] });
    },
    onError: (err) => {
      setActionErr(err instanceof ApiClientError ? err.message : "Could not submit correction.");
    },
  });

  const withdrawMutation = useMutation({
    mutationFn: (vals: WithdrawValues) =>
      apiRequest(`/customer/claims/${claimId}/withdrawal-requests`, {
        method: "POST",
        body: JSON.stringify({ reason: vals.reason }),
      }),
    onSuccess: async () => {
      setActionErr(null);
      setActionMsg("Claim withdrawn cleanly.");
      withdrawForm.reset();
      await queryClient.invalidateQueries({ queryKey: ["customer-claim-detail", userScope, claimId] });
      await queryClient.invalidateQueries({ queryKey: ["customer-claim-timeline", userScope, claimId] });
    },
    onError: (err) => {
      setActionErr(err instanceof ApiClientError ? err.message : "Could not withdraw claim.");
    },
  });

  const handleDownloadEvidence = async (docId: string) => {
    setActionErr(null);
    try {
      const res = await apiRequest<{ download_url: string }>(
        `/customer/claims/${claimId}/documents/${docId}/download`
      );
      window.open(res.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setActionErr(err instanceof ApiClientError ? err.message : "Failed to issue download URL.");
    }
  };

  const detail = detailQuery.data;
  const timeline = Array.isArray(timelineQuery.data) ? timelineQuery.data : [];
  const infoReqs = Array.isArray(infoRequestsQuery.data) ? infoRequestsQuery.data : [];
  const assessments = Array.isArray(assessmentsQuery.data) ? assessmentsQuery.data : [];
  const decisions = Array.isArray(decisionQuery.data) ? decisionQuery.data : [];
  const settlements = Array.isArray(settlementQuery.data) ? settlementQuery.data : [];

  return (
    <AppShell title="Claim Details & Timeline">
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <Button asChild variant="ghost" size="sm">
            <Link to="/claims">
              <ArrowLeft className="h-4 w-4" />
              Back to Claims
            </Link>
          </Button>
        </div>

        {actionErr && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertDescription>{actionErr}</AlertDescription>
          </Alert>
        )}
        {actionMsg && (
          <Alert variant="info">
            <AlertDescription>{actionMsg}</AlertDescription>
          </Alert>
        )}

        {detailQuery.isLoading ? (
          <LoadingSkeleton className="h-64 w-full" />
        ) : detailQuery.isError || !detail ? (
          <SectionErrorState
            message={
              detailQuery.error instanceof ApiClientError
                ? detailQuery.error.message
                : "Could not load claim details."
            }
            onRetry={() => void detailQuery.refetch()}
          />
        ) : (
          <div className="space-y-6">
            {/* Claim Header */}
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle className="font-mono text-xl">{detail.claim.claim_number}</CardTitle>
                    <CardDescription>
                      {detail.claim.vehicle_display} &middot; {detail.claim.insurer_name} (
                      {detail.claim.masked_policy_number})
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant="info">
                      Status: {detail.claim.customer_status.replaceAll("_", " ")}
                    </Badge>
                    <Badge
                      variant={
                        detail.claim.insurer_claim_reference ? "success" : "warning"
                      }
                    >
                      Insurer Ref: {detail.claim.insurer_claim_reference || "Not Yet Confirmed"}
                    </Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3 border-t pt-4 text-xs">
                <Alert variant={detail.claim.insurer_claim_reference ? "success" : "warning"}>
                  <AlertTitle>Registration Status</AlertTitle>
                  <AlertDescription>{detail.claim.insurer_registration_notice}</AlertDescription>
                </Alert>
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <p className="text-muted-foreground">Accident Date &amp; Zone</p>
                    <p className="font-medium">
                      {formatShortDate(detail.claim.accident_at)} ({detail.claim.accident_timezone})
                    </p>
                  </div>
                  <div>
                    <p className="text-muted-foreground">Location</p>
                    <p className="font-medium">{detail.accident_location_address || "Not supplied"}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground">Customer Estimate (Non-Binding)</p>
                    <p className="font-mono font-medium">
                      {detail.claim.customer_estimated_amount_paise !== null
                        ? formatPaiseINR(detail.claim.customer_estimated_amount_paise)
                        : "Not supplied"}
                    </p>
                  </div>
                </div>
                {detail.accident_description && (
                  <p className="rounded border bg-muted/20 p-2.5">{detail.accident_description}</p>
                )}
              </CardContent>
            </Card>

            {claimId && <ClaimTrackingCard claimId={claimId} />}

            {/* Timeline & Evidence */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Processing Timeline</CardTitle>
                  <CardDescription>Customer-visible lifecycle audit history.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  {timeline.length === 0 ? (
                    <p className="text-muted-foreground">No timeline events recorded yet.</p>
                  ) : (
                    <ul className="space-y-2.5">
                      {timeline.map((ev) => (
                        <li key={ev.id} className="flex items-start gap-2.5 rounded border p-2.5">
                          <Clock className="mt-0.5 h-3.5 w-3.5 text-primary shrink-0" />
                          <div>
                            <p className="font-medium">{ev.description}</p>
                            <p className="text-[11px] text-muted-foreground">
                              {formatShortDate(ev.created_at)} &middot; Source: {ev.source}
                            </p>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Evidence &amp; Documents</CardTitle>
                  <CardDescription>Private signed downloads expire in 180 seconds.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5 text-xs">
                  {detail.documents.length === 0 ? (
                    <p className="text-muted-foreground">No evidence documents attached.</p>
                  ) : (
                    <ul className="divide-y rounded border">
                      {detail.documents.map((d) => (
                        <li key={d.id} className="flex items-center justify-between px-3 py-2">
                          <div className="flex items-center gap-2">
                            <FileText className="h-4 w-4 text-primary" />
                            <div>
                              <p className="font-medium">{d.original_filename}</p>
                              <p className="text-[11px] text-muted-foreground">
                                {d.evidence_category.replaceAll("_", " ")} &middot;{" "}
                                {d.verification_status.replaceAll("_", " ")}
                              </p>
                            </div>
                          </div>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleDownloadEvidence(d.id)}
                          >
                            <Download className="h-3.5 w-3.5" aria-hidden="true" />
                            Download
                          </Button>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Additional Information Requests */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Additional Information Requests</CardTitle>
                <CardDescription>
                  Respond to authorized claims officer or insurer follow-up requests.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {infoReqs.length === 0 ? (
                  <p className="text-muted-foreground">No additional information requested.</p>
                ) : (
                  infoReqs.map((req) => (
                    <div key={req.id} className="rounded border p-3 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono font-semibold">{req.request_reference}</span>
                        <Badge variant={req.status === "open" ? "warning" : "outline"}>
                          {req.status.replaceAll("_", " ")}
                        </Badge>
                      </div>
                      <p>{req.request_description}</p>
                      {req.responses.length > 0 && (
                        <div className="rounded bg-muted/40 p-2 space-y-1">
                          {req.responses.map((r) => (
                            <p key={r.id}>
                              <strong>v{r.submission_version}:</strong> {r.response_text}
                            </p>
                          ))}
                        </div>
                      )}
                      {["open", "in_progress", "additional_information_requested"].includes(req.status) && (
                        <div>
                          {activeRequestId === req.id ? (
                            <form
                              onSubmit={infoForm.handleSubmit((vals) =>
                                infoMutation.mutate({ requestId: req.id, text: vals.responseText })
                              )}
                              className="space-y-2"
                            >
                              <Input
                                placeholder="Enter requested explanation or confirmation..."
                                {...infoForm.register("responseText")}
                              />
                              <div className="flex gap-2">
                                <Button type="submit" size="sm" disabled={infoMutation.isPending}>
                                  Submit Response
                                </Button>
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => setActiveRequestId(null)}
                                >
                                  Cancel
                                </Button>
                              </div>
                            </form>
                          ) : (
                            <Button size="sm" onClick={() => setActiveRequestId(req.id)}>
                              Respond to Request
                            </Button>
                          )}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            {/* Phase 5: Dynamic Document Checklist & AI Indicative Claim Estimate */}
            {claimId && <ClaimIntelligenceSection claimId={claimId} />}

            {/* Assessments, Decision & Settlement */}
            <div className="grid gap-6 lg:grid-cols-3">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Assessments</CardTitle>
                  <CardDescription>Indicative AI vs official surveyor updates.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2 text-xs">
                  {assessments.length === 0 ? (
                    <p className="text-muted-foreground">No assessments recorded yet.</p>
                  ) : (
                    assessments.map((a) => (
                      <div key={a.id} className="rounded border p-2.5 space-y-1">
                        <div className="flex items-center justify-between gap-1">
                          <span className="font-semibold capitalize">
                            {a.assessment_type.replaceAll("_", " ")}
                          </span>
                          <Badge variant={a.is_preliminary_ai ? "warning" : "success"}>
                            {a.is_preliminary_ai ? "Indicative AI Only" : "Authorized Assessment"}
                          </Badge>
                        </div>
                        {a.assessed_amount_paise !== null && (
                          <p className="font-mono font-semibold">
                            {formatPaiseINR(a.assessed_amount_paise)}
                          </p>
                        )}
                        {a.summary_text && <p className="text-muted-foreground">{a.summary_text}</p>}
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Authorized Decision</CardTitle>
                  <CardDescription>Recorded strictly by authorized claims reviewers.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2 text-xs">
                  {decisions.length === 0 ? (
                    <p className="text-muted-foreground">Decision pending authorized review.</p>
                  ) : (
                    decisions.map((d) => (
                      <div key={d.id} className="rounded border p-2.5 space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold capitalize flex items-center gap-1">
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                            {d.decision_type.replaceAll("_", " ")}
                          </span>
                        </div>
                        {d.approved_amount_paise !== null && (
                          <p className="font-mono font-semibold">
                            Approved: {formatPaiseINR(d.approved_amount_paise)}
                          </p>
                        )}
                        {d.customer_visible_reason && <p>{d.customer_visible_reason}</p>}
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Settlement Status</CardTitle>
                  <CardDescription>Confirmed payment lifecycle separate from approval.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-2 text-xs">
                  {settlements.length === 0 ? (
                    <p className="text-muted-foreground">No settlement initiated yet.</p>
                  ) : (
                    settlements.map((s) => (
                      <div key={s.id} className="rounded border p-2.5 space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold">{s.settlement_reference}</span>
                          <Badge variant={s.settlement_status === "settled" ? "success" : "info"}>
                            {s.settlement_status.replaceAll("_", " ")}
                          </Badge>
                        </div>
                        <p className="font-mono">
                          Net Payable: <strong>{formatPaiseINR(s.net_payable_paise)}</strong>
                        </p>
                        <p className="text-muted-foreground">
                          Gross: {formatPaiseINR(s.gross_amount_paise)} &middot; Deductible:{" "}
                          {formatPaiseINR(s.deductible_paise)}
                        </p>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Correction & Withdrawal */}
            {!["settled", "rejected", "withdrawn", "closed", "draft"].includes(
              detail.claim.customer_status
            ) && (
              <div className="grid gap-6 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">Request Amendment / Correction</CardTitle>
                    <CardDescription>
                      Submitted claim fields remain immutable; request an auditable correction.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <form
                      onSubmit={corrForm.handleSubmit((vals) => corrMutation.mutate(vals))}
                      className="space-y-3 text-xs"
                    >
                      <div className="space-y-1">
                        <Label htmlFor="corrField">Field to Amend</Label>
                        <select
                          id="corrField"
                          {...corrForm.register("fieldKey")}
                          className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-xs"
                        >
                          <option value="accident_city">Accident City</option>
                          <option value="accident_state">Accident State</option>
                          <option value="accident_location_address">Accident Location</option>
                          <option value="accident_description">Accident Description</option>
                        </select>
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="corrVal">Proposed Value</Label>
                        <Input id="corrVal" {...corrForm.register("proposedValue")} />
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="corrExp">Explanation</Label>
                        <Input id="corrExp" {...corrForm.register("explanation")} />
                      </div>
                      <Button type="submit" size="sm" disabled={corrMutation.isPending}>
                        <Scale className="h-3.5 w-3.5" aria-hidden="true" />
                        Submit Correction Request
                      </Button>
                    </form>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">Withdraw Claim</CardTitle>
                    <CardDescription>
                      Permitted only prior to final decision/approval.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <form
                      onSubmit={withdrawForm.handleSubmit((vals) => withdrawMutation.mutate(vals))}
                      className="space-y-3 text-xs"
                    >
                      <div className="space-y-1">
                        <Label htmlFor="wdReason">Withdrawal Reason</Label>
                        <Input id="wdReason" {...withdrawForm.register("reason")} />
                      </div>
                      <Button
                        type="submit"
                        size="sm"
                        variant="destructive"
                        disabled={withdrawMutation.isPending}
                      >
                        <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                        Withdraw Claim
                      </Button>
                    </form>
                  </CardContent>
                </Card>
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
