import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import type {
  MotorClaimAssessmentItem,
  MotorClaimAssessmentWorkspaceData,
} from "@/types/motorAssessment";

const OUTCOMES = [
  "READY_FOR_AUTHORISED_DECISION",
  "ADDITIONAL_INFORMATION_REQUIRED",
  "REFER_TO_FRAUD_INVESTIGATION",
  "REFER_TO_UNDERWRITING",
  "REFER_TO_SUPERVISOR",
  "FURTHER_TECHNICAL_ASSESSMENT_REQUIRED",
  "ASSESSMENT_INCOMPLETE",
] as const;

const REVIEW_STATUSES = [
  "VERIFIED",
  "NOT_VERIFIED",
  "ADDITIONAL_INFORMATION_REQUIRED",
  "NOT_APPLICABLE",
  "REQUIRES_SPECIALIST_REVIEW",
] as const;

export function MotorClaimAssessmentWorkspace({ claimId }: { claimId: string }) {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<"overview" | "coverage" | "form" | "history">("form");
  const [outcome, setOutcome] = useState<string>("ASSESSMENT_INCOMPLETE");
  const [summary, setSummary] = useState("");
  const [keyFindings, setKeyFindings] = useState("");
  const [unresolvedIssues, setUnresolvedIssues] = useState("");
  const [recommendedAction, setRecommendedAction] = useState("");
  const [coverageStatus, setCoverageStatus] = useState<string>("NOT_VERIFIED");
  const [docStatus, setDocStatus] = useState<string>("NOT_VERIFIED");
  const [confirmSubmit, setConfirmSubmit] = useState(false);
  const [amendReason, setAmendReason] = useState("");
  const [amendNotes, setAmendNotes] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const wsQuery = useQuery({
    queryKey: ["staff-motor-assessment-workspace", claimId],
    queryFn: () =>
      apiRequest<MotorClaimAssessmentWorkspaceData>(`/staff/motor/claims/${claimId}/assessment`),
  });

  const current = wsQuery.data?.current_assessment ?? null;

  useEffect(() => {
    if (current) {
      setOutcome(current.assessment_outcome);
      setSummary(current.assessment_summary);
      setKeyFindings(current.key_findings);
      setUnresolvedIssues(current.unresolved_issues);
      setRecommendedAction(current.recommended_next_action);
      const covRev = current.reviews.find((r) => r.review_category === "policy_coverage_review");
      const docRev = current.reviews.find((r) => r.review_category === "document_review");
      if (covRev) setCoverageStatus(covRev.review_status);
      if (docRev) setDocStatus(docRev.review_status);
    }
  }, [current?.id, current?.updated_at]);

  const draftMutation = useMutation({
    mutationFn: () => {
      const payload = {
        review_category: "standard_motor_review",
        assessment_outcome: outcome,
        assessment_summary: summary,
        key_findings: keyFindings,
        unresolved_issues: unresolvedIssues,
        recommended_next_action: recommendedAction,
        reviews: [
          {
            review_category: "document_review",
            review_status: docStatus,
            findings: "Reviewed uploaded claim documents and OCR extractions.",
            observations: "",
            checklist: {},
          },
          {
            review_category: "policy_coverage_review",
            review_status: coverageStatus,
            findings: "Checked policy validity on incident date and deductibles.",
            observations: "",
            checklist: {},
          },
        ],
      };
      if (current && ["DRAFT", "IN_PROGRESS", "RETURNED_FOR_REVISION"].includes(current.assessment_status)) {
        return apiRequest<MotorClaimAssessmentItem>(`/staff/motor/assessments/${current.id}/draft`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      }
      return apiRequest<MotorClaimAssessmentItem>(`/staff/motor/claims/${claimId}/assessment/draft`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: (saved) => {
      setMsg(`Assessment draft ${saved.assessment_reference} saved to PostgreSQL.`);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-assessment-workspace", claimId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to save assessment draft."),
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      apiRequest<MotorClaimAssessmentItem>(`/staff/motor/assessments/${current?.id}/submit`, {
        method: "POST",
        body: JSON.stringify({
          confirm_submission: confirmSubmit,
          assessment_outcome: outcome,
          assessment_summary: summary,
          key_findings: keyFindings,
          recommended_next_action: recommendedAction,
        }),
      }),
    onSuccess: (saved) => {
      setMsg(`Assessment ${saved.assessment_reference} submitted and locked in PostgreSQL.`);
      setErr(null);
      setConfirmSubmit(false);
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-assessment-workspace", claimId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to submit assessment."),
  });

  const amendMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/staff/motor/assessments/${current?.id}/amendments`, {
        method: "POST",
        body: JSON.stringify({
          amendment_reason: amendReason,
          amendment_notes: amendNotes,
          recommended_outcome: outcome,
        }),
      }),
    onSuccess: () => {
      setMsg("Formal amendment recorded without overwriting original submitted assessment.");
      setErr(null);
      setAmendReason("");
      setAmendNotes("");
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-assessment-workspace", claimId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to record amendment."),
  });

  const ws = wsQuery.data;
  if (!ws) {
    return null;
  }

  const isSubmitted = current?.assessment_status === "SUBMITTED" || current?.assessment_status === "COMPLETED";

  return (
    <div className="space-y-3 rounded-md border p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-semibold">Claims Officer Structured Assessment</p>
          <p className="text-muted-foreground">
            {current
              ? `${current.assessment_reference} (v${current.assessment_version}) • Status: ${current.assessment_status}`
              : "No assessment draft created yet"}
          </p>
        </div>
        <div className="flex flex-wrap gap-1">
          <Button size="sm" variant={activeTab === "overview" ? "default" : "outline"} onClick={() => setActiveTab("overview")}>
            Policy &amp; Fraud
          </Button>
          <Button size="sm" variant={activeTab === "coverage" ? "default" : "outline"} onClick={() => setActiveTab("coverage")}>
            Financials
          </Button>
          <Button size="sm" variant={activeTab === "form" ? "default" : "outline"} onClick={() => setActiveTab("form")}>
            Assessment Form
          </Button>
          <Button size="sm" variant={activeTab === "history" ? "default" : "outline"} onClick={() => setActiveTab("history")}>
            History ({ws.assessment_history.length})
          </Button>
        </div>
      </div>

      {msg && <Alert>{msg}</Alert>}
      {err && <Alert variant="destructive">{err}</Alert>}

      {activeTab === "overview" && (
        <div className="space-y-2">
          <div className="rounded border p-2 space-y-1">
            <p className="font-semibold">Policy &amp; Vehicle Verification</p>
            <p>
              Policy: {ws.policy_info.policy_number_masked} ({ws.policy_info.policy_type}) • Valid on incident date:{" "}
              <Badge variant={ws.policy_info.valid_on_incident_date ? "default" : "destructive"}>
                {ws.policy_info.valid_on_incident_date ? "Yes" : "No"}
              </Badge>
            </p>
            <p>
              Vehicle: {ws.vehicle_info.make} {ws.vehicle_info.model} ({ws.vehicle_info.manufacturing_year}) •{" "}
              {ws.vehicle_info.registration_number}
            </p>
          </div>
          <div className="rounded border p-2 space-y-1">
            <p className="font-semibold">Fraud Investigation Status</p>
            {ws.fraud_investigation ? (
              <>
                <p>
                  {ws.fraud_investigation.investigation_reference} • Analyst: {ws.fraud_investigation.analyst_name} •{" "}
                  Status: <Badge variant="outline">{ws.fraud_investigation.investigation_status}</Badge>
                </p>
                {ws.fraud_investigation.is_incomplete && (
                  <p className="text-amber-600">Investigation is still incomplete — do not treat as proof of fraud.</p>
                )}
                {ws.fraud_investigation.submitted_notes.map((n) => (
                  <p key={n.id} className="text-muted-foreground">
                    [{n.note_category}] {n.investigation_summary}
                  </p>
                ))}
              </>
            ) : (
              <p className="text-muted-foreground">No fraud investigation record associated with this claim.</p>
            )}
          </div>
        </div>
      )}

      {activeTab === "coverage" && (
        <div className="rounded border p-2 space-y-1">
          <p className="font-semibold">Financial Assessment Summary</p>
          <p>
            Customer Reported:{" "}
            {typeof ws.financial_summary.customer_estimated_amount_paise === "number"
              ? formatPaiseINR(ws.financial_summary.customer_estimated_amount_paise)
              : "Not provided"}
          </p>
          <p>
            ML Predicted Amount:{" "}
            {typeof ws.financial_summary.predicted_claim_amount_paise === "number"
              ? formatPaiseINR(ws.financial_summary.predicted_claim_amount_paise)
              : "Unavailable"}
          </p>
          <p>
            Estimated Reserve:{" "}
            {typeof ws.financial_summary.estimated_reserve_paise === "number"
              ? formatPaiseINR(ws.financial_summary.estimated_reserve_paise)
              : "Unavailable"}
          </p>
          <p>
            Policy IDV:{" "}
            {typeof ws.financial_summary.policy_idv_paise === "number"
              ? formatPaiseINR(ws.financial_summary.policy_idv_paise)
              : "Unavailable"}
          </p>
          <p className="text-muted-foreground">{ws.financial_summary.notice}</p>
        </div>
      )}

      {activeTab === "form" && (
        <div className="space-y-2">
          <div className="grid gap-2 sm:grid-cols-2">
            <div>
              <Label htmlFor="asm-doc-rev">Document Review Status</Label>
              <select
                id="asm-doc-rev"
                disabled={isSubmitted}
                value={docStatus}
                onChange={(e) => setDocStatus(e.target.value)}
                className="flex h-8 w-full rounded-md border bg-background px-2 text-xs"
              >
                {REVIEW_STATUSES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <Label htmlFor="asm-cov-rev">Policy Coverage Review</Label>
              <select
                id="asm-cov-rev"
                disabled={isSubmitted}
                value={coverageStatus}
                onChange={(e) => setCoverageStatus(e.target.value)}
                className="flex h-8 w-full rounded-md border bg-background px-2 text-xs"
              >
                {REVIEW_STATUSES.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
          </div>

          <Label htmlFor="asm-outcome">Recommended Assessment Outcome</Label>
          <select
            id="asm-outcome"
            disabled={isSubmitted}
            value={outcome}
            onChange={(e) => setOutcome(e.target.value)}
            className="flex h-8 w-full rounded-md border bg-background px-2 text-xs"
          >
            {OUTCOMES.map((o) => (
              <option key={o} value={o}>{o}</option>
            ))}
          </select>

          <Label htmlFor="asm-summary">Assessment Summary</Label>
          <textarea
            id="asm-summary"
            rows={2}
            disabled={isSubmitted}
            className="w-full rounded-md border bg-background p-2 text-xs"
            placeholder="Structured assessment summary (min 10 chars to submit)..."
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
          />

          <Label htmlFor="asm-findings">Key Findings</Label>
          <Input
            id="asm-findings"
            disabled={isSubmitted}
            placeholder="Key findings from policy, OCR, ML, and evidence review..."
            value={keyFindings}
            onChange={(e) => setKeyFindings(e.target.value)}
          />

          <div className="grid gap-2 sm:grid-cols-2">
            <Input
              disabled={isSubmitted}
              placeholder="Unresolved issues (optional)..."
              value={unresolvedIssues}
              onChange={(e) => setUnresolvedIssues(e.target.value)}
            />
            <Input
              disabled={isSubmitted}
              placeholder="Recommended next action..."
              value={recommendedAction}
              onChange={(e) => setRecommendedAction(e.target.value)}
            />
          </div>

          {!isSubmitted ? (
            <div className="space-y-2 pt-1">
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="outline" disabled={draftMutation.isPending} onClick={() => draftMutation.mutate()}>
                  Save Assessment Draft
                </Button>
                {current && (
                  <>
                    <label className="flex items-center gap-1.5 text-xs">
                      <input
                        type="checkbox"
                        checked={confirmSubmit}
                        onChange={(e) => setConfirmSubmit(e.target.checked)}
                      />
                      Confirm formal assessment submission
                    </label>
                    <Button
                      size="sm"
                      disabled={!confirmSubmit || submitMutation.isPending}
                      onClick={() => submitMutation.mutate()}
                    >
                      Submit Assessment
                    </Button>
                  </>
                )}
              </div>
            </div>
          ) : (
            <div className="space-y-2 border-t pt-2">
              <p className="font-semibold">Record Formal Amendment (Original Submission Preserved)</p>
              <div className="grid gap-2 sm:grid-cols-3">
                <Input placeholder="Amendment reason..." value={amendReason} onChange={(e) => setAmendReason(e.target.value)} />
                <Input placeholder="Amendment notes..." value={amendNotes} onChange={(e) => setAmendNotes(e.target.value)} />
                <Button
                  size="sm"
                  variant="outline"
                  disabled={amendReason.trim().length < 5 || amendNotes.trim().length < 10 || amendMutation.isPending}
                  onClick={() => amendMutation.mutate()}
                >
                  Add Amendment
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === "history" && (
        <div className="space-y-2">
          {ws.assessment_history.length === 0 ? (
            <p className="text-muted-foreground">No assessment history recorded yet.</p>
          ) : (
            ws.assessment_history.map((h) => (
              <div key={h.id} className="rounded border p-2 space-y-1">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{h.assessment_reference} (v{h.assessment_version})</span>
                  <Badge variant="outline">{h.assessment_status}</Badge>
                </div>
                <p>Outcome: {h.assessment_outcome}</p>
                <p className="text-muted-foreground">{h.assessment_summary}</p>
                {h.amendments.map((am) => (
                  <p key={am.id} className="border-t pt-1 text-muted-foreground">
                    Amendment: {am.amendment_reason} — {am.amendment_notes}
                  </p>
                ))}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
