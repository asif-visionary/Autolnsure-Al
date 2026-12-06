import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import type {
  FraudAssistantDraftResponse,
  FraudInvestigationDashboardResponse,
  FraudInvestigationDetailResponse,
  FraudNoteItem,
} from "@/types/fraudInvestigation";

const NOTE_CATEGORIES = [
  "Initial Review",
  "Document Review",
  "Policy Verification",
  "Claim Information Review",
  "Vehicle Information Review",
  "Evidence Analysis",
  "Risk Indicator Analysis",
  "Additional Information Request",
  "Investigation Update",
  "Final Investigation Summary",
] as const;

export function FraudInvestigationWorkspace({ canInvestigate }: { canInvestigate: boolean }) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [claimSearch, setClaimSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Note editor state
  const [noteCategory, setNoteCategory] = useState<string>("Initial Review");
  const [summary, setSummary] = useState("");
  const [observations, setObservations] = useState("");
  const [evidenceReviewed, setEvidenceReviewed] = useState("");
  const [inconsistencies, setInconsistencies] = useState("");
  const [recommendedAction, setRecommendedAction] = useState("");
  const [parentNoteId, setParentNoteId] = useState<string | null>(null);
  const [editingDraftId, setEditingDraftId] = useState<string | null>(null);
  const [isAiDraft, setIsAiDraft] = useState(false);

  // Evidence & Outcome state
  const [evCategory, setEvCategory] = useState("Document Review");
  const [evDescription, setEvDescription] = useState("");
  const [outcomeType, setOutcomeType] = useState("NO_SIGNIFICANT_CONCERN_IDENTIFIED");
  const [outcomeSummary, setOutcomeSummary] = useState("");
  const [statusReason, setStatusReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const dashboardQuery = useQuery({
    queryKey: ["staff-fraud-investigations", statusFilter, riskFilter, claimSearch],
    queryFn: () => {
      const params = new URLSearchParams();
      if (statusFilter) params.set("status_filter", statusFilter);
      if (riskFilter) params.set("risk_category", riskFilter);
      if (claimSearch.trim()) params.set("claim_reference", claimSearch.trim());
      const qs = params.toString();
      return apiRequest<FraudInvestigationDashboardResponse>(
        `/staff/fraud/investigations${qs ? `?${qs}` : ""}`
      );
    },
  });

  const detailQuery = useQuery({
    queryKey: ["staff-fraud-investigation-detail", selectedId],
    queryFn: () =>
      apiRequest<FraudInvestigationDetailResponse>(`/staff/fraud/investigations/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const refreshAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["staff-fraud-investigations"] });
    void queryClient.invalidateQueries({ queryKey: ["staff-fraud-investigation-detail", selectedId] });
  };

  const resetNoteForm = () => {
    setSummary("");
    setObservations("");
    setEvidenceReviewed("");
    setInconsistencies("");
    setRecommendedAction("");
    setParentNoteId(null);
    setEditingDraftId(null);
    setIsAiDraft(false);
  };

  const saveNoteMutation = useMutation({
    mutationFn: (mode: "draft" | "submitted" | "addendum") => {
      if (editingDraftId) {
        return apiRequest(`/staff/fraud/drafts/${editingDraftId}`, {
          method: "PUT",
          body: JSON.stringify({
            note_category: noteCategory,
            investigation_summary: summary,
            observations,
            evidence_reviewed: evidenceReviewed,
            identified_inconsistencies: inconsistencies,
            recommended_next_action: recommendedAction,
            submit: mode === "submitted",
          }),
        });
      }
      const endpoint =
        mode === "draft"
          ? `/staff/fraud/investigations/${selectedId}/drafts`
          : `/staff/fraud/investigations/${selectedId}/notes`;
      return apiRequest(endpoint, {
        method: "POST",
        body: JSON.stringify({
          note_category: noteCategory,
          investigation_summary: summary,
          observations,
          evidence_reviewed: evidenceReviewed,
          identified_inconsistencies: inconsistencies,
          recommended_next_action: recommendedAction,
          note_status: mode,
          parent_note_id: mode === "addendum" ? parentNoteId : null,
          is_ai_assisted_draft: isAiDraft,
        }),
      });
    },
    onSuccess: (_, mode) => {
      setMsg(
        mode === "draft"
          ? "Investigation draft saved to database."
          : mode === "addendum"
            ? "Addendum recorded while preserving original submitted note."
            : "Investigation note submitted and persisted."
      );
      setErr(null);
      resetNoteForm();
      refreshAll();
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to save note."),
  });

  const statusMutation = useMutation({
    mutationFn: (newStatus: string) =>
      apiRequest(`/staff/fraud/investigations/${selectedId}/status`, {
        method: "POST",
        body: JSON.stringify({
          new_status: newStatus,
          reason: statusReason.trim() || `Status updated to ${newStatus}`,
        }),
      }),
    onSuccess: () => {
      setMsg("Investigation status updated.");
      setErr(null);
      setStatusReason("");
      refreshAll();
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Status update failed."),
  });

  const completeMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/staff/fraud/investigations/${selectedId}/complete`, {
        method: "POST",
        body: JSON.stringify({
          outcome_type: outcomeType,
          outcome_summary: outcomeSummary.trim(),
        }),
      }),
    onSuccess: () => {
      setMsg("Investigation completed and outcome recorded.");
      setErr(null);
      setOutcomeSummary("");
      refreshAll();
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Completion failed."),
  });

  const evidenceMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/staff/fraud/investigations/${selectedId}/evidence`, {
        method: "POST",
        body: JSON.stringify({
          evidence_category: evCategory,
          description: evDescription.trim(),
          source_type: "analyst_observation",
        }),
      }),
    onSuccess: () => {
      setMsg("Evidence reference recorded.");
      setErr(null);
      setEvDescription("");
      refreshAll();
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to add evidence."),
  });

  const assistantMutation = useMutation({
    mutationFn: () =>
      apiRequest<FraudAssistantDraftResponse>(
        `/staff/fraud/investigations/${selectedId}/assistant-draft`
      ),
    onSuccess: (res) => {
      setSummary(res.draft_summary);
      setObservations(res.checklist.map((c) => `- ${c}`).join("\n"));
      setIsAiDraft(true);
      setMsg(res.advisory_label);
      setErr(null);
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "AI draft unavailable."),
  });

  const loadDraftIntoEditor = (n: FraudNoteItem) => {
    setEditingDraftId(n.id);
    setNoteCategory(n.note_category);
    setSummary(n.investigation_summary);
    setObservations(n.observations);
    setEvidenceReviewed(n.evidence_reviewed);
    setInconsistencies(n.identified_inconsistencies);
    setRecommendedAction(n.recommended_next_action);
    setIsAiDraft(n.is_ai_assisted_draft);
  };

  const metrics = dashboardQuery.data?.metrics;
  const queue = dashboardQuery.data?.investigations ?? [];
  const detail = detailQuery.data;

  return (
    <div className="space-y-6">
      {msg && <Alert><AlertDescription>{msg}</AlertDescription></Alert>}
      {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}

      {metrics && (
        <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6 text-xs">
          <Card><CardHeader className="pb-1"><CardTitle className="text-xs">My Active</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{metrics.my_active}</p></CardContent></Card>
          <Card><CardHeader className="pb-1"><CardTitle className="text-xs">New / Assigned</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{metrics.new_count}</p></CardContent></Card>
          <Card><CardHeader className="pb-1"><CardTitle className="text-xs">Under Investigation</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{metrics.under_investigation}</p></CardContent></Card>
          <Card><CardHeader className="pb-1"><CardTitle className="text-xs">Evidence Required</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{metrics.additional_evidence_required}</p></CardContent></Card>
          <Card><CardHeader className="pb-1"><CardTitle className="text-xs">Escalated</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{metrics.escalated}</p></CardContent></Card>
          <Card><CardHeader className="pb-1"><CardTitle className="text-xs">Completed</CardTitle></CardHeader><CardContent><p className="text-xl font-bold">{metrics.completed}</p></CardContent></Card>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Fraud Investigation Queue</CardTitle>
          <CardDescription>
            Assigned investigations triggered by ML risk indicators or authorised escalations.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-2 sm:grid-cols-3">
            <Input
              placeholder="Filter by claim reference..."
              value={claimSearch}
              onChange={(e) => setClaimSearch(e.target.value)}
            />
            <select
              aria-label="Filter by investigation status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="flex h-9 rounded-md border bg-background px-2 text-xs"
            >
              <option value="">All Statuses</option>
              <option value="ASSIGNED">ASSIGNED</option>
              <option value="UNDER_INVESTIGATION">UNDER_INVESTIGATION</option>
              <option value="ADDITIONAL_EVIDENCE_REQUIRED">ADDITIONAL_EVIDENCE_REQUIRED</option>
              <option value="ESCALATED">ESCALATED</option>
              <option value="COMPLETED">COMPLETED</option>
            </select>
            <select
              aria-label="Filter by risk category"
              value={riskFilter}
              onChange={(e) => setRiskFilter(e.target.value)}
              className="flex h-9 rounded-md border bg-background px-2 text-xs"
            >
              <option value="">All Risk Categories</option>
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
          </div>

          {queue.length === 0 ? (
            <p className="text-sm text-muted-foreground">No fraud investigations match the current filters.</p>
          ) : (
            <div className="space-y-2">
              {queue.map((inv) => (
                <div
                  key={inv.id}
                  className={`flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-xs ${
                    selectedId === inv.id ? "border-primary bg-primary/5" : ""
                  }`}
                >
                  <div>
                    <p className="font-semibold">
                      {inv.investigation_reference} • {inv.claim_reference}
                    </p>
                    <p className="text-muted-foreground">
                      Priority: {inv.investigation_priority} • Model: {inv.model_version} • Score Type: {inv.score_type}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={inv.risk_category === "HIGH" || inv.risk_category === "CRITICAL" ? "destructive" : "secondary"}>
                      {inv.risk_category}
                    </Badge>
                    <Badge variant="outline">{inv.investigation_status}</Badge>
                    <Button size="sm" variant="outline" onClick={() => setSelectedId(inv.id)}>
                      Open Investigation
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {detail && (
        <div className="space-y-6">
          <Alert>
            <AlertTitle>{detail.advisory_label}</AlertTitle>
            <AlertDescription>
              Investigation {detail.investigation.investigation_reference} • Claim{" "}
              {detail.claim_info.claim_reference} ({detail.claim_info.claim_status})
            </AlertDescription>
          </Alert>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle className="text-base">Claim &amp; ML Assessment Context</CardTitle></CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="rounded border p-2 space-y-1">
                  <p className="font-semibold">Claim Information</p>
                  <p>Vehicle: {detail.claim_info.vehicle_make_model} ({detail.claim_info.vehicle_registration})</p>
                  <p>Policy: {detail.claim_info.policy_reference}</p>
                  <p>Location: {detail.claim_info.incident_location}</p>
                  <p>Description: {detail.claim_info.incident_description}</p>
                </div>
                {detail.ml_fraud_assessment && (
                  <div className="rounded border p-2 space-y-1">
                    <p className="font-semibold">ML Fraud Assessment</p>
                    <p>
                      Score: {detail.ml_fraud_assessment.risk_score ?? "N/A"} ({detail.ml_fraud_assessment.score_type})
                    </p>
                    <p>Risk Category: {detail.ml_fraud_assessment.risk_category}</p>
                    <p>Indicators: {detail.ml_fraud_assessment.indicators.join("; ")}</p>
                  </div>
                )}
                <div className="rounded border p-2 space-y-1">
                  <p className="font-semibold">Prediction &amp; Reserve (Non-binding)</p>
                  <p>
                    Predicted Claim:{" "}
                    {typeof detail.prediction_and_reserve.predicted_claim_amount_paise === "number"
                      ? formatPaiseINR(detail.prediction_and_reserve.predicted_claim_amount_paise)
                      : "Unavailable"}
                  </p>
                  <p>
                    Reserve Estimate:{" "}
                    {typeof detail.prediction_and_reserve.estimated_reserve_paise === "number"
                      ? formatPaiseINR(detail.prediction_and_reserve.estimated_reserve_paise)
                      : "Unavailable"}
                  </p>
                </div>
                <div className="rounded border p-2 space-y-1">
                  <p className="font-semibold">Supporting Documents ({detail.supporting_documents.length})</p>
                  {detail.supporting_documents.map((doc) => (
                    <div key={doc.id} className="border-t pt-1">
                      <p className="font-medium">{doc.original_filename} ({doc.document_type})</p>
                      <p className="text-muted-foreground">OCR: {doc.ocr_status} • Verification: {doc.verification_status}</p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Investigation Notes Editor</CardTitle>
                <CardDescription>
                  Submitted notes are immutable in PostgreSQL. Corrections create addenda.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {canInvestigate && (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Label htmlFor="inv-note-category">Note Category</Label>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={assistantMutation.isPending}
                        onClick={() => assistantMutation.mutate()}
                      >
                        Generate AI Draft Assistance
                      </Button>
                    </div>
                    <select
                      id="inv-note-category"
                      value={noteCategory}
                      onChange={(e) => setNoteCategory(e.target.value)}
                      className="flex h-9 w-full rounded-md border bg-background px-2 text-xs"
                    >
                      {NOTE_CATEGORIES.map((cat) => (
                        <option key={cat} value={cat}>{cat}</option>
                      ))}
                    </select>
                    <Label htmlFor="inv-note-summary">Investigation Summary (Required)</Label>
                    <Input
                      id="inv-note-summary"
                      placeholder="Concise summary of findings..."
                      value={summary}
                      onChange={(e) => setSummary(e.target.value)}
                    />
                    <Label htmlFor="inv-note-obs">Observations &amp; Findings</Label>
                    <textarea
                      id="inv-note-obs"
                      rows={3}
                      className="w-full rounded-md border bg-background p-2 text-xs"
                      placeholder="Detailed analyst observations..."
                      value={observations}
                      onChange={(e) => setObservations(e.target.value)}
                    />
                    <div className="grid gap-2 sm:grid-cols-2">
                      <Input
                        placeholder="Evidence reviewed..."
                        value={evidenceReviewed}
                        onChange={(e) => setEvidenceReviewed(e.target.value)}
                      />
                      <Input
                        placeholder="Potential inconsistencies..."
                        value={inconsistencies}
                        onChange={(e) => setInconsistencies(e.target.value)}
                      />
                    </div>
                    <Input
                      placeholder="Recommended next action..."
                      value={recommendedAction}
                      onChange={(e) => setRecommendedAction(e.target.value)}
                    />
                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={summary.trim().length < 5 || saveNoteMutation.isPending}
                        onClick={() => saveNoteMutation.mutate("draft")}
                      >
                        Save Draft
                      </Button>
                      <Button
                        size="sm"
                        disabled={summary.trim().length < 5 || saveNoteMutation.isPending}
                        onClick={() => saveNoteMutation.mutate(parentNoteId ? "addendum" : "submitted")}
                      >
                        {parentNoteId ? "Submit Addendum" : "Submit Investigation Note"}
                      </Button>
                      {(editingDraftId || parentNoteId) && (
                        <Button size="sm" variant="ghost" onClick={resetNoteForm}>
                          Cancel
                        </Button>
                      )}
                    </div>
                  </>
                )}

                <div className="space-y-2 border-t pt-3">
                  <p className="font-semibold">Persisted Investigation Notes ({detail.notes.length})</p>
                  {detail.notes.map((n) => (
                    <div key={n.id} className="rounded border p-2 space-y-1">
                      <div className="flex flex-wrap items-center justify-between gap-1">
                        <span className="font-semibold">{n.note_category}</span>
                        <div className="flex gap-1">
                          {n.is_ai_assisted_draft && <Badge variant="outline">AI-Assisted Draft</Badge>}
                          <Badge variant={n.note_status === "draft" ? "secondary" : "default"}>
                            {n.note_status}
                          </Badge>
                        </div>
                      </div>
                      <p>{n.investigation_summary}</p>
                      {n.observations && <p className="text-muted-foreground">{n.observations}</p>}
                      {canInvestigate && n.note_status === "draft" && (
                        <Button size="sm" variant="outline" onClick={() => loadDraftIntoEditor(n)}>
                          Edit Draft
                        </Button>
                      )}
                      {canInvestigate && n.note_status === "submitted" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setParentNoteId(n.id);
                            setNoteCategory("Investigation Update");
                          }}
                        >
                          Add Addendum
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          {canInvestigate && (
            <Card>
              <CardHeader><CardTitle className="text-base">Evidence, Status &amp; Outcome</CardTitle></CardHeader>
              <CardContent className="grid gap-4 lg:grid-cols-2 text-xs">
                <div className="space-y-2">
                  <p className="font-semibold">Add Evidence Reference</p>
                  <div className="flex gap-2">
                    <Input placeholder="Category" value={evCategory} onChange={(e) => setEvCategory(e.target.value)} />
                    <Input placeholder="Evidence description..." value={evDescription} onChange={(e) => setEvDescription(e.target.value)} />
                    <Button size="sm" disabled={evDescription.trim().length < 5} onClick={() => evidenceMutation.mutate()}>
                      Add
                    </Button>
                  </div>
                  <p className="font-semibold pt-2">Status Transition</p>
                  <Input placeholder="Transition reason..." value={statusReason} onChange={(e) => setStatusReason(e.target.value)} />
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" variant="outline" onClick={() => statusMutation.mutate("UNDER_INVESTIGATION")}>Start Investigation</Button>
                    <Button size="sm" variant="outline" onClick={() => statusMutation.mutate("ADDITIONAL_EVIDENCE_REQUIRED")}>Request Evidence</Button>
                    <Button size="sm" variant="destructive" onClick={() => statusMutation.mutate("ESCALATED")}>Escalate</Button>
                  </div>
                </div>
                <div className="space-y-2">
                  <p className="font-semibold">Complete Investigation &amp; Record Outcome</p>
                  <select
                    aria-label="Investigation outcome"
                    value={outcomeType}
                    onChange={(e) => setOutcomeType(e.target.value)}
                    className="flex h-9 w-full rounded-md border bg-background px-2 text-xs"
                  >
                    <option value="NO_SIGNIFICANT_CONCERN_IDENTIFIED">NO_SIGNIFICANT_CONCERN_IDENTIFIED</option>
                    <option value="INCONSISTENCY_REQUIRES_CLARIFICATION">INCONSISTENCY_REQUIRES_CLARIFICATION</option>
                    <option value="ADDITIONAL_EVIDENCE_REQUIRED">ADDITIONAL_EVIDENCE_REQUIRED</option>
                    <option value="FURTHER_INVESTIGATION_RECOMMENDED">FURTHER_INVESTIGATION_RECOMMENDED</option>
                    <option value="REFERRED_FOR_AUTHORISED_REVIEW">REFERRED_FOR_AUTHORISED_REVIEW</option>
                    <option value="INSUFFICIENT_INFORMATION">INSUFFICIENT_INFORMATION</option>
                  </select>
                  <Input
                    placeholder="Documented outcome summary (min 10 chars)..."
                    value={outcomeSummary}
                    onChange={(e) => setOutcomeSummary(e.target.value)}
                  />
                  <Button
                    size="sm"
                    disabled={outcomeSummary.trim().length < 10 || completeMutation.isPending}
                    onClick={() => completeMutation.mutate()}
                  >
                    Complete Investigation
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
