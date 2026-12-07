import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, FileCheck2, ShieldAlert, UserPlus } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { FinanceSettlementWorkspace } from "@/components/staff/FinanceSettlementWorkspace";
import { FraudInvestigationWorkspace } from "@/components/staff/FraudInvestigationWorkspace";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import type {
  FraudCaseItem,
  FraudRiskItem,
  StaffActivityItem,
  StaffApplicationSummary,
  StaffCustomerSearchItem,
  StaffDocumentFieldReviewResponse,
  StaffDocumentQueueItem,
  StaffDocumentReviewFieldItem,
  StaffDocumentReviewResponse,
  StaffNotificationItem,
  StaffProfileData,
  StaffRefundItem,
  StaffSupportTicketItem,
  StaffTransactionItem,
  SupervisorOverview,
} from "@/types/staff";

/* -------------------------------------------------------------------------
 * 1. Applications & Underwriting Workspace
 * ------------------------------------------------------------------------- */
export function StaffApplicationsSection({ canUnderwrite }: { canUnderwrite: boolean }) {
  const queryClient = useQueryClient();
  const [lineFilter, setLineFilter] = useState("");
  const [selectedApp, setSelectedApp] = useState<StaffApplicationSummary | null>(null);
  const [observations, setObservations] = useState("");
  const [recommendation, setRecommendation] = useState("");
  const [riskRating, setRiskRating] = useState<"standard" | "substandard" | "high_risk" | "declined">("standard");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const appsQuery = useQuery({
    queryKey: ["staff-applications", lineFilter],
    queryFn: () =>
      apiRequest<StaffApplicationSummary[]>(
        `/staff/applications${lineFilter ? `?insurance_type=${lineFilter}` : ""}`
      ),
  });

  const decideMutation = useMutation({
    mutationFn: (decision: "info_requested" | "recommended_approve" | "approved" | "rejected" | "escalated") =>
      apiRequest(
        `/staff/applications/${selectedApp?.insurance_type}/${selectedApp?.id}/underwrite`,
        {
          method: "POST",
          body: JSON.stringify({
            decision,
            risk_rating: riskRating,
            observations: observations.trim() || "Underwriting review completed.",
            recommendation: recommendation.trim() || `Underwriting ${decision}`,
          }),
        }
      ),
    onSuccess: () => {
      setMsg("Underwriting decision recorded in audit log.");
      setErr(null);
      setObservations("");
      setRecommendation("");
      void queryClient.invalidateQueries({ queryKey: ["staff-applications"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Underwriting action failed."),
  });

  return (
    <div className="space-y-6">
      {msg && <Alert><AlertDescription>{msg}</AlertDescription></Alert>}
      {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}

      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Applications &amp; Underwriting</h2>
        <select
          aria-label="Filter applications by insurance type"
          value={lineFilter}
          onChange={(e) => setLineFilter(e.target.value)}
          className="h-9 rounded-md border bg-background px-3 text-sm"
        >
          <option value="">All Lines</option>
          <option value="motor">Motor</option>
          <option value="health">Health</option>
          <option value="life">Life</option>
        </select>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">Application Queue</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {appsQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading applications...</p>
            ) : (appsQuery.data ?? []).length === 0 ? (
              <p className="text-sm text-muted-foreground">No applications found.</p>
            ) : (
              (appsQuery.data ?? []).map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => setSelectedApp(a)}
                  className={`flex w-full items-center justify-between rounded-md border p-3 text-left text-sm ${
                    selectedApp?.id === a.id ? "border-primary bg-primary/5" : ""
                  }`}
                >
                  <div>
                    <p className="font-mono text-xs font-semibold">{a.application_reference}</p>
                    <p className="text-xs text-muted-foreground">
                      {a.insurance_type.toUpperCase()} • {a.product_name} •{" "}
                      {formatPaiseINR(a.coverage_amount_paise)}
                    </p>
                  </div>
                  <Badge variant="outline">{a.status}</Badge>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Underwriting Review</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {!selectedApp ? (
              <p className="text-sm text-muted-foreground">Select an application to review.</p>
            ) : (
              <>
                <div className="rounded-md bg-muted/40 p-3 text-xs space-y-1">
                  <p><strong>Reference:</strong> {selectedApp.application_reference}</p>
                  <p><strong>Line:</strong> {selectedApp.insurance_type.toUpperCase()}</p>
                  <p><strong>Coverage:</strong> {formatPaiseINR(selectedApp.coverage_amount_paise)}</p>
                  <p><strong>Status:</strong> {selectedApp.status}</p>
                </div>
                {canUnderwrite && (
                  <div className="space-y-2">
                    <Label htmlFor="uw-risk">Risk Rating</Label>
                    <select
                      id="uw-risk"
                      value={riskRating}
                      onChange={(e) => setRiskRating(e.target.value as "standard" | "substandard" | "high_risk" | "declined")}
                      className="flex h-9 w-full rounded-md border bg-background px-3 text-sm"
                    >
                      <option value="standard">Standard</option>
                      <option value="substandard">Substandard</option>
                      <option value="high_risk">High Risk</option>
                      <option value="declined">Declined</option>
                    </select>
                    <Label htmlFor="uw-obs">Underwriting Observations</Label>
                    <Input id="uw-obs" value={observations} onChange={(e) => setObservations(e.target.value)} placeholder="Medical/financial/vehicle risk notes..." />
                    <Label htmlFor="uw-rec">Recommendation</Label>
                    <Input id="uw-rec" value={recommendation} onChange={(e) => setRecommendation(e.target.value)} placeholder="Recommendation summary..." />
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button size="sm" onClick={() => decideMutation.mutate("approved")} disabled={decideMutation.isPending}>Approve</Button>
                      <Button size="sm" variant="outline" onClick={() => decideMutation.mutate("recommended_approve")} disabled={decideMutation.isPending}>Recommend Approve</Button>
                      <Button size="sm" variant="outline" onClick={() => decideMutation.mutate("info_requested")} disabled={decideMutation.isPending}>Request Info</Button>
                      <Button size="sm" variant="destructive" onClick={() => decideMutation.mutate("rejected")} disabled={decideMutation.isPending}>Reject</Button>
                    </div>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 2. Document Verification & PaddleOCR Workspace
 * ------------------------------------------------------------------------- */
export function StaffDocumentsSection({ canVerify }: { canVerify: boolean }) {
  const queryClient = useQueryClient();
  const [selectedDocId, setSelectedDocId] = useState<string | null>(null);
  const [verifyNote, setVerifyNote] = useState("");
  const [editingFieldId, setEditingFieldId] = useState<string | null>(null);
  const [fieldCorrVal, setFieldCorrVal] = useState("");
  const [fieldCorrReason, setFieldCorrReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const docsQuery = useQuery({
    queryKey: ["staff-documents"],
    queryFn: () => apiRequest<StaffDocumentQueueItem[]>("/staff/documents/verification-queue"),
  });

  const reviewQuery = useQuery({
    queryKey: ["staff-document-review", selectedDocId],
    queryFn: () => apiRequest<StaffDocumentReviewResponse>(`/staff/documents/${selectedDocId}/review`),
    enabled: Boolean(selectedDocId),
  });

  const verifyMutation = useMutation({
    mutationFn: (status: "under_review" | "verified" | "rejected" | "additional_information_required") =>
      apiRequest(`/staff/documents/${selectedDocId}/verify`, {
        method: "POST",
        body: JSON.stringify({ status, note: verifyNote.trim() || `Marked ${status}` }),
      }),
    onSuccess: () => {
      setMsg("Document verification status updated.");
      setErr(null);
      setVerifyNote("");
      void queryClient.invalidateQueries({ queryKey: ["staff-documents"] });
      void queryClient.invalidateQueries({ queryKey: ["staff-document-review", selectedDocId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Verification failed."),
  });

  const fieldReviewMutation = useMutation({
    mutationFn: ({
      fieldId,
      review_status,
      corrected_value,
      reason,
    }: {
      fieldId: string;
      review_status: "accepted" | "corrected" | "rejected";
      corrected_value?: string;
      reason?: string;
    }) =>
      apiRequest<StaffDocumentFieldReviewResponse>(`/staff/documents/${selectedDocId}/fields/${fieldId}`, {
        method: "PATCH",
        body: JSON.stringify({
          review_status,
          corrected_value: corrected_value?.trim() || undefined,
          reason: reason?.trim() || `Field ${review_status} by staff`,
        }),
      }),
    onSuccess: (res) => {
      setMsg(res.message);
      setErr(null);
      setEditingFieldId(null);
      setFieldCorrVal("");
      setFieldCorrReason("");
      void queryClient.invalidateQueries({ queryKey: ["staff-document-review", selectedDocId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Field review failed."),
  });

  const validationVariant = (status: string): "default" | "secondary" | "destructive" | "outline" => {
    if (status === "valid") return "default";
    if (status === "invalid" || status === "missing") return "destructive";
    return "secondary";
  };

  const reviewVariant = (status: string): "default" | "secondary" | "destructive" | "outline" => {
    if (status === "accepted") return "default";
    if (status === "rejected") return "destructive";
    if (status === "corrected") return "outline";
    return "secondary";
  };

  const renderFieldRow = (field: StaffDocumentReviewFieldItem) => {
    const isEditing = editingFieldId === field.id;
    return (
      <div key={field.id} className="rounded-md border p-3 text-xs space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="font-semibold">{field.field_name}</p>
            <p className="text-sm font-mono">{field.extracted_value ?? <span className="text-muted-foreground italic">Missing</span>}</p>
          </div>
          <div className="flex flex-wrap items-center gap-1">
            <Badge variant="outline">{Math.round(field.confidence * 100)}% conf</Badge>
            <Badge variant={validationVariant(field.validation_status)}>{field.validation_status}</Badge>
            <Badge variant={reviewVariant(field.review_status)}>{field.review_status}</Badge>
          </div>
        </div>
        {canVerify && (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button
              size="sm"
              variant="outline"
              disabled={fieldReviewMutation.isPending}
              onClick={() => fieldReviewMutation.mutate({ fieldId: field.id, review_status: "accepted" })}
            >
              Accept
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={fieldReviewMutation.isPending}
              onClick={() => {
                setEditingFieldId(isEditing ? null : field.id);
                setFieldCorrVal(field.extracted_value ?? "");
                setFieldCorrReason("");
              }}
            >
              Correct
            </Button>
            <Button
              size="sm"
              variant="destructive"
              disabled={fieldReviewMutation.isPending}
              onClick={() => fieldReviewMutation.mutate({ fieldId: field.id, review_status: "rejected" })}
            >
              Reject
            </Button>
          </div>
        )}
        {isEditing && canVerify && (
          <div className="grid gap-2 pt-2 border-t sm:grid-cols-3">
            <Input
              aria-label={`Corrected value for ${field.field_name}`}
              placeholder="Corrected value"
              value={fieldCorrVal}
              onChange={(e) => setFieldCorrVal(e.target.value)}
            />
            <Input
              aria-label={`Correction reason for ${field.field_name}`}
              placeholder="Reason for correction"
              value={fieldCorrReason}
              onChange={(e) => setFieldCorrReason(e.target.value)}
            />
            <Button
              size="sm"
              disabled={!fieldCorrVal.trim() || fieldReviewMutation.isPending}
              onClick={() =>
                fieldReviewMutation.mutate({
                  fieldId: field.id,
                  review_status: "corrected",
                  corrected_value: fieldCorrVal,
                  reason: fieldCorrReason || "Human OCR correction",
                })
              }
            >
              Save Correction
            </Button>
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <Alert>
        <FileCheck2 className="h-4 w-4" />
        <AlertTitle>PaddleOCR Document Verification</AlertTitle>
        <AlertDescription>
          Original customer documents and raw OCR results are never silently mutated. All human
          corrections are recorded as separate audit entries.
        </AlertDescription>
      </Alert>
      {msg && <Alert><AlertDescription>{msg}</AlertDescription></Alert>}
      {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}

      <Card>
        <CardHeader><CardTitle className="text-base">Document Verification Queue</CardTitle></CardHeader>
        <CardContent className="grid gap-2 md:grid-cols-2">
          {(docsQuery.data ?? []).length === 0 ? (
            <p className="text-sm text-muted-foreground">No documents in verification queue.</p>
          ) : (
            (docsQuery.data ?? []).map((d) => (
              <button
                key={d.id}
                type="button"
                onClick={() => {
                  setSelectedDocId(d.id);
                  setEditingFieldId(null);
                }}
                className={`flex w-full items-center justify-between rounded-md border p-3 text-left text-xs ${
                  selectedDocId === d.id ? "border-primary bg-primary/5" : ""
                }`}
              >
                <div>
                  <p className="font-semibold">{d.original_filename}</p>
                  <p className="text-muted-foreground">
                    {d.document_type} • OCR: {d.ocr_status}
                    {d.ocr_confidence !== null ? ` (${Math.round(d.ocr_confidence * 100)}%)` : ""}
                  </p>
                </div>
                <div className="flex gap-1">
                  {d.duplicate_alert && <Badge variant="destructive">Duplicate</Badge>}
                  {d.inconsistency_alert && <Badge variant="destructive">Low Conf</Badge>}
                  <Badge variant="secondary">{d.verification_status}</Badge>
                </div>
              </button>
            ))
          )}
        </CardContent>
      </Card>

      {!reviewQuery.data ? (
        <Card>
          <CardContent className="py-8 text-center text-sm text-muted-foreground">
            Select a document from the queue above to open the two-panel OCR verification workspace.
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Document &amp; Redacted OCR Text</CardTitle>
              <CardDescription>
                {reviewQuery.data.document.original_filename} • {reviewQuery.data.document.document_type}
                {reviewQuery.data.ocr_provider ? ` • ${reviewQuery.data.ocr_provider}` : ""}
                {reviewQuery.data.page_count ? ` • ${reviewQuery.data.page_count} page(s)` : ""}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {reviewQuery.data.inconsistency_reasons.length > 0 && (
                <Alert variant="destructive">
                  <AlertTriangle className="h-4 w-4" />
                  <AlertTitle>Review Warnings</AlertTitle>
                  <AlertDescription>
                    {reviewQuery.data.inconsistency_reasons.join(" ")}
                  </AlertDescription>
                </Alert>
              )}
              <div className="rounded-md bg-muted/40 p-3 text-xs space-y-2">
                <p className="font-semibold">Redacted OCR Text Output</p>
                <pre className="max-h-80 overflow-auto whitespace-pre-wrap font-mono text-xs text-muted-foreground">
                  {reviewQuery.data.raw_ocr_text_redacted || "No OCR text extracted yet."}
                </pre>
              </div>
              {reviewQuery.data.corrections.length > 0 && (
                <div className="rounded-md border p-3 text-xs space-y-1">
                  <p className="font-semibold">Recorded Human Corrections</p>
                  {reviewQuery.data.corrections.map((c) => (
                    <p key={c.id} className="text-muted-foreground">{c.notes}</p>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Extracted Fields &amp; Verification</CardTitle>
              <CardDescription>
                Accept, correct, or reject individual fields without altering raw OCR results.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {reviewQuery.data.fields.length === 0 ? (
                <p className="text-sm text-muted-foreground">No structured fields extracted yet.</p>
              ) : (
                <div className="space-y-2">
                  {reviewQuery.data.fields.map(renderFieldRow)}
                </div>
              )}

              {canVerify && (
                <div className="space-y-3 border-t pt-3">
                  <Label htmlFor="doc-verify-note">Overall Document Verification Note</Label>
                  <Input
                    id="doc-verify-note"
                    value={verifyNote}
                    onChange={(e) => setVerifyNote(e.target.value)}
                    placeholder="Verification outcome note..."
                  />
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" onClick={() => verifyMutation.mutate("verified")}>Verify Document</Button>
                    <Button size="sm" variant="outline" onClick={() => verifyMutation.mutate("additional_information_required")}>Request Corrected Doc</Button>
                    <Button size="sm" variant="destructive" onClick={() => verifyMutation.mutate("rejected")}>Reject Document</Button>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 3. Fraud & Risk Workspace
 * ------------------------------------------------------------------------- */
export function StaffFraudSection({ canInvestigate }: { canInvestigate: boolean }) {
  const queryClient = useQueryClient();
  const [outcomeNote, setOutcomeNote] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const assessmentsQuery = useQuery({
    queryKey: ["staff-fraud-assessments"],
    queryFn: () => apiRequest<FraudRiskItem[]>("/staff/fraud/assessments"),
  });

  const casesQuery = useQuery({
    queryKey: ["staff-fraud-cases"],
    queryFn: () => apiRequest<FraudCaseItem[]>("/staff/fraud/cases"),
  });

  const updateCaseMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest(`/staff/fraud/cases/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          outcome_summary: outcomeNote.trim() || `Investigation status updated to ${status}`,
        }),
      }),
    onSuccess: () => {
      setMsg("Fraud case updated.");
      setOutcomeNote("");
      void queryClient.invalidateQueries({ queryKey: ["staff-fraud-cases"] });
    },
  });

  return (
    <div className="space-y-6">
      <Alert>
        <ShieldAlert className="h-4 w-4" />
        <AlertTitle>Advisory Risk Indicators Only</AlertTitle>
        <AlertDescription>
          IsolationForest &amp; rule-based risk scores are investigation assistance indicators and
          must never be treated as proof of fraud.
        </AlertDescription>
      </Alert>
      {msg && <Alert><AlertDescription>{msg}</AlertDescription></Alert>}

      <FraudInvestigationWorkspace canInvestigate={canInvestigate} />

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">AI Risk Assessments</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {(assessmentsQuery.data ?? []).map((a) => (
              <div key={a.claim_id} className="rounded-md border p-3 text-xs space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold">{a.claim_reference}</span>
                  <Badge variant={a.risk_category === "elevated" ? "destructive" : "secondary"}>
                    Score {a.risk_score.toFixed(2)} ({a.risk_category})
                  </Badge>
                </div>
                <p className="text-muted-foreground">Model: {a.model_version} ({a.scoring_method})</p>
                {a.detected_anomalies.length > 0 && (
                  <p className="text-amber-700 dark:text-amber-400">
                    Indicators: {a.detected_anomalies.join("; ")}
                  </p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Investigation Cases</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            {canInvestigate && (
              <Input
                placeholder="Investigation outcome note..."
                value={outcomeNote}
                onChange={(e) => setOutcomeNote(e.target.value)}
              />
            )}
            {(casesQuery.data ?? []).length === 0 ? (
              <p className="text-sm text-muted-foreground">No escalated fraud cases open.</p>
            ) : (
              (casesQuery.data ?? []).map((fc) => (
                <div key={fc.id} className="rounded-md border p-3 text-xs space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold">{fc.case_reference}</span>
                    <Badge>{fc.status}</Badge>
                  </div>
                  <p>{fc.explanation_summary}</p>
                  {canInvestigate && (
                    <div className="flex flex-wrap gap-1.5">
                      <Button size="sm" variant="outline" onClick={() => updateCaseMutation.mutate({ id: fc.id, status: "under_investigation" })}>Investigate</Button>
                      <Button size="sm" variant="outline" onClick={() => updateCaseMutation.mutate({ id: fc.id, status: "no_concern_identified" })}>No Concern</Button>
                      <Button size="sm" variant="destructive" onClick={() => updateCaseMutation.mutate({ id: fc.id, status: "escalated" })}>Escalate</Button>
                    </div>
                  )}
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
 * 4. Customers & Support Workspace
 * ------------------------------------------------------------------------- */
export function StaffCustomersSupportSection({ mode }: { mode: "customers" | "support" }) {
  const queryClient = useQueryClient();
  const [searchQ, setSearchQ] = useState("");
  const [resolutionNote, setResolutionNote] = useState("");

  const customersQuery = useQuery({
    queryKey: ["staff-customers", searchQ],
    queryFn: () => apiRequest<StaffCustomerSearchItem[]>(`/staff/customers/search?q=${encodeURIComponent(searchQ)}`),
    enabled: mode === "customers",
  });

  const ticketsQuery = useQuery({
    queryKey: ["staff-support-tickets"],
    queryFn: () => apiRequest<StaffSupportTicketItem[]>("/staff/support/tickets"),
    enabled: mode === "support",
  });

  const ticketMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest(`/staff/support/tickets/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, resolution_note: resolutionNote.trim() || `Updated to ${status}` }),
      }),
    onSuccess: () => {
      setResolutionNote("");
      void queryClient.invalidateQueries({ queryKey: ["staff-support-tickets"] });
    },
  });

  if (mode === "customers") {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Scoped Customer Search</CardTitle>
          <CardDescription>Displays only non-sensitive operational fields required for support</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Input placeholder="Search by display name, city, or state..." value={searchQ} onChange={(e) => setSearchQ(e.target.value)} />
          <div className="space-y-2">
            {(customersQuery.data ?? []).map((c) => (
              <div key={c.id} className="flex items-center justify-between rounded-md border p-3 text-xs">
                <div>
                  <p className="font-semibold">{c.display_name ?? "Customer"}</p>
                  <p className="text-muted-foreground">{c.city ?? "-"}, {c.state ?? "-"} • Lang: {c.preferred_language}</p>
                </div>
                <div className="flex gap-2">
                  <Badge variant="outline">{c.policies_count} policies</Badge>
                  <Badge variant="secondary">{c.open_tickets_count} open tickets</Badge>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Support Tickets &amp; Communications</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <Input placeholder="Resolution or escalation note..." value={resolutionNote} onChange={(e) => setResolutionNote(e.target.value)} />
        {(ticketsQuery.data ?? []).length === 0 ? (
          <p className="text-sm text-muted-foreground">No support tickets in queue.</p>
        ) : (
          (ticketsQuery.data ?? []).map((t) => (
            <div key={t.id} className="rounded-md border p-3 text-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-mono font-semibold">{t.ticket_reference} — {t.subject}</span>
                <Badge>{t.status}</Badge>
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" onClick={() => ticketMutation.mutate({ id: t.id, status: "in_progress" })}>In Progress</Button>
                <Button size="sm" variant="outline" onClick={() => ticketMutation.mutate({ id: t.id, status: "escalated" })}>Escalate</Button>
                <Button size="sm" onClick={() => ticketMutation.mutate({ id: t.id, status: "resolved" })}>Resolve</Button>
              </div>
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}

/* -------------------------------------------------------------------------
 * 5. Finance Workspace (Reserves, Transactions, Maker-Checker Refunds)
 * ------------------------------------------------------------------------- */
export function StaffFinanceSection({ canApproveRefunds }: { canApproveRefunds: boolean }) {
  const queryClient = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const reservesQuery = useQuery({
    queryKey: ["staff-finance-reserves"],
    queryFn: () =>
      apiRequest<{
        open_claims_count: number;
        portfolio_reserve_paise: number;
        captured_payments_count: number;
        captured_payments_total_paise: number;
        refunds_count: number;
        disclaimer: string;
      }>("/staff/finance/reserves"),
  });

  const txQuery = useQuery({
    queryKey: ["staff-finance-tx"],
    queryFn: () => apiRequest<StaffTransactionItem[]>("/staff/finance/transactions"),
  });

  const refundsQuery = useQuery({
    queryKey: ["staff-finance-refunds"],
    queryFn: () => apiRequest<StaffRefundItem[]>("/staff/finance/refunds"),
  });

  const refundMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: "approved" | "rejected" }) =>
      apiRequest(`/staff/finance/refunds/${id}/approve`, {
        method: "POST",
        body: JSON.stringify({ decision, note: `Finance maker-checker ${decision}` }),
      }),
    onSuccess: () => {
      setMsg("Refund decision processed.");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-finance-refunds"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Refund action blocked."),
  });

  return (
    <div className="space-y-6">
      <FinanceSettlementWorkspace />
      {msg && <Alert><CheckCircle2 className="h-4 w-4" /><AlertDescription>{msg}</AlertDescription></Alert>}
      {err && <Alert variant="destructive"><AlertTriangle className="h-4 w-4" /><AlertDescription>{err}</AlertDescription></Alert>}

      {reservesQuery.data && (
        <div className="grid gap-4 sm:grid-cols-3">
          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">Portfolio Reserve</CardTitle></CardHeader>
            <CardContent><p className="text-xl font-bold">{formatPaiseINR(reservesQuery.data.portfolio_reserve_paise)}</p></CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">Captured Payments</CardTitle></CardHeader>
            <CardContent><p className="text-xl font-bold">{formatPaiseINR(reservesQuery.data.captured_payments_total_paise)}</p></CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2"><CardTitle className="text-sm text-muted-foreground">Open Claims / Refunds</CardTitle></CardHeader>
            <CardContent><p className="text-xl font-bold">{reservesQuery.data.open_claims_count} / {reservesQuery.data.refunds_count}</p></CardContent>
          </Card>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-base">Recent Razorpay Transactions</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {(txQuery.data ?? []).map((tx) => (
              <div key={tx.id} className="flex items-center justify-between rounded border p-2.5 text-xs">
                <span className="font-mono">{tx.gateway_payment_id ?? tx.id.slice(0, 8)}</span>
                <span>{formatPaiseINR(tx.amount_paise)}</span>
                <Badge variant="outline">{tx.payment_status}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-base">Maker-Checker Refund Queue</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {(refundsQuery.data ?? []).map((r) => (
              <div key={r.id} className="rounded border p-2.5 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{formatPaiseINR(r.refund_amount_paise)}</span>
                  <Badge>{r.refund_status}</Badge>
                </div>
                <p className="text-muted-foreground">{r.reason}</p>
                {canApproveRefunds && (r.refund_status === "requested" || r.refund_status === "pending") && (
                  <div className="flex gap-2">
                    <Button size="sm" onClick={() => refundMutation.mutate({ id: r.id, decision: "approved" })}>Approve Refund</Button>
                    <Button size="sm" variant="destructive" onClick={() => refundMutation.mutate({ id: r.id, decision: "rejected" })}>Reject</Button>
                  </div>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 6. Operations Supervisor & Reports
 * ------------------------------------------------------------------------- */
export function StaffSupervisorReportsSection() {
  const supQuery = useQuery({
    queryKey: ["staff-supervisor-overview"],
    queryFn: () => apiRequest<SupervisorOverview>("/staff/supervisor/overview"),
  });

  if (supQuery.isLoading) return <p className="text-sm text-muted-foreground">Loading operational reports...</p>;
  if (supQuery.isError || !supQuery.data) {
    return (
      <Alert>
        <AlertDescription>
          Department supervisor metrics require Supervisor or Administrator permissions.
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-4">
        <Card><CardHeader className="pb-2"><CardTitle className="text-sm">Team Members</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold">{supQuery.data.total_team_members}</p></CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-sm">Open Tasks</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold">{supQuery.data.total_open_tasks}</p></CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-sm">Escalated</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold text-destructive">{supQuery.data.total_escalated_tasks}</p></CardContent></Card>
        <Card><CardHeader className="pb-2"><CardTitle className="text-sm">Overdue</CardTitle></CardHeader><CardContent><p className="text-2xl font-bold text-amber-600">{supQuery.data.total_overdue_tasks}</p></CardContent></Card>
      </div>

      <Card>
        <CardHeader><CardTitle className="text-base">Team Workload Allocation</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {supQuery.data.team_workload.map((m) => (
            <div key={m.staff_id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3 text-xs">
              <div>
                <p className="font-semibold">{m.full_name}</p>
                <p className="text-muted-foreground">{m.role}</p>
              </div>
              <div className="flex gap-2">
                <Badge variant="outline">Open: {m.open_tasks}</Badge>
                <Badge variant="destructive">Escalated: {m.escalated_tasks}</Badge>
                <Badge variant="secondary">Done Today: {m.completed_today}</Badge>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 7. Admin Staff Provisioning & Audit Logs
 * ------------------------------------------------------------------------- */
export function StaffAdminSection() {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [roleCode, setRoleCode] = useState("claims_officer");
  const [scope, setScope] = useState("all");
  const [msg, setMsg] = useState<string | null>(null);

  const staffListQuery = useQuery({
    queryKey: ["staff-admin-members"],
    queryFn: () =>
      apiRequest<
        {
          id: string;
          employee_code: string;
          full_name: string;
          work_email: string;
          role: string;
          employment_status: string;
          account_status: string;
        }[]
      >("/staff/admin/staff"),
  });

  const auditQuery = useQuery({
    queryKey: ["staff-admin-audit"],
    queryFn: () => apiRequest<StaffActivityItem[]>("/staff/admin/audit-logs"),
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ email: string; invite_token_preview?: string }>("/staff/admin/invitations", {
        method: "POST",
        body: JSON.stringify({
          email,
          full_name: fullName,
          role_code: roleCode,
          insurance_scope: scope,
        }),
      }),
    onSuccess: (res) => {
      setMsg(`Invitation created for ${res.email}.`);
      setEmail("");
      setFullName("");
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, account_status }: { id: string; account_status: "active" | "suspended" | "deactivated" }) =>
      apiRequest(`/staff/admin/staff/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ account_status, reason: `Admin status change to ${account_status}` }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["staff-admin-members"] });
    },
  });

  return (
    <div className="space-y-6">
      {msg && <Alert><AlertDescription>{msg}</AlertDescription></Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <UserPlus className="h-4 w-4" />
            Invite Authorized Staff Member
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form
            className="grid gap-3 sm:grid-cols-5"
            onSubmit={(e) => {
              e.preventDefault();
              if (email && fullName) inviteMutation.mutate();
            }}
          >
            <Input type="email" placeholder="Work email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Input placeholder="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            <select aria-label="Staff role" value={roleCode} onChange={(e) => setRoleCode(e.target.value)} className="h-9 rounded-md border bg-background px-2 text-xs">
              <option value="claims_officer">Claims Officer</option>
              <option value="underwriter">Underwriter</option>
              <option value="document_verifier">Document Verifier</option>
              <option value="fraud_investigator">Fraud &amp; Risk Analyst</option>
              <option value="customer_support">Customer Support</option>
              <option value="finance_manager">Finance Officer</option>
              <option value="operations_supervisor">Operations Supervisor</option>
              <option value="admin">Administrator</option>
            </select>
            <select aria-label="Insurance scope" value={scope} onChange={(e) => setScope(e.target.value)} className="h-9 rounded-md border bg-background px-2 text-xs">
              <option value="all">All Lines</option>
              <option value="motor">Motor</option>
              <option value="health">Health</option>
              <option value="life">Life</option>
            </select>
            <Button type="submit" disabled={inviteMutation.isPending}>Send Invite</Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-base">Staff Directory &amp; Access Control</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {(staffListQuery.data ?? []).map((s) => (
            <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-3 text-xs">
              <div>
                <p className="font-semibold">{s.full_name} ({s.employee_code})</p>
                <p className="text-muted-foreground">{s.work_email} • {s.role}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={s.account_status === "active" ? "secondary" : "destructive"}>{s.account_status}</Badge>
                {s.account_status === "active" ? (
                  <Button size="sm" variant="outline" onClick={() => statusMutation.mutate({ id: s.id, account_status: "suspended" })}>Suspend</Button>
                ) : (
                  <Button size="sm" variant="outline" onClick={() => statusMutation.mutate({ id: s.id, account_status: "active" })}>Reactivate</Button>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="text-base">Staff Audit Logs</CardTitle></CardHeader>
        <CardContent className="space-y-1.5">
          {(auditQuery.data ?? []).slice(0, 15).map((a) => (
            <div key={a.id} className="flex justify-between rounded border px-3 py-1.5 text-xs">
              <span className="font-mono">{a.action} ({a.actor_role})</span>
              <span className="text-muted-foreground">{new Date(a.created_at).toLocaleString()}</span>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

/* -------------------------------------------------------------------------
 * 8. Notifications & My Profile
 * ------------------------------------------------------------------------- */
export function StaffNotificationsSection() {
  const queryClient = useQueryClient();
  const notifQuery = useQuery({
    queryKey: ["staff-notifications"],
    queryFn: () => apiRequest<StaffNotificationItem[]>("/staff/notifications"),
  });

  const readMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/staff/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["staff-notifications"] }),
  });

  return (
    <Card>
      <CardHeader><CardTitle className="text-base">Staff Notifications</CardTitle></CardHeader>
      <CardContent className="space-y-2">
        {(notifQuery.data ?? []).length === 0 ? (
          <p className="text-sm text-muted-foreground">You are all caught up.</p>
        ) : (
          (notifQuery.data ?? []).map((n) => (
            <div key={n.id} className="flex items-center justify-between rounded border p-3 text-xs">
              <div>
                <p className="font-semibold">{n.title}</p>
                <p className="text-muted-foreground">{n.body}</p>
              </div>
              {!n.is_read && (
                <Button size="sm" variant="outline" onClick={() => readMutation.mutate(n.id)}>Mark Read</Button>
              )}
            </div>
          ))
        )}
      </CardContent>
    </Card>
  );
}

export function StaffProfileSection({ profile }: { profile: StaffProfileData | null }) {
  if (!profile) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">My Staff Profile &amp; Effective Permissions</CardTitle>
        <CardDescription>Server-authoritative role, department, and delegated limits</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <div className="grid gap-3 sm:grid-cols-2">
          <div><strong>Employee Code:</strong> {profile.employee_code}</div>
          <div><strong>Name:</strong> {profile.full_name}</div>
          <div><strong>Role:</strong> {profile.role_display_name}</div>
          <div><strong>Department:</strong> {profile.department_name ?? "Operations"}</div>
          <div><strong>Insurance Scope:</strong> {profile.insurance_scope.toUpperCase()}</div>
          <div><strong>MFA / AAL:</strong> {profile.aal.toUpperCase()} ({profile.mfa_enrolled ? "Enrolled" : "Not Enrolled"})</div>
        </div>
        <div>
          <p className="mb-2 text-xs font-semibold uppercase text-muted-foreground">Effective Permissions</p>
          <div className="flex flex-wrap gap-1.5">
            {profile.permissions.map((p) => (
              <Badge key={p} variant="outline" className="font-mono text-[10px]">{p}</Badge>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
