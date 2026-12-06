import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import type {
  DecisionQueueResponse,
  DecisionReviewWorkspaceData,
  MotorClaimDecisionItem,
} from "@/types/motorDecision";

const DECISION_TYPES = [
  "APPROVE",
  "REJECT",
  "RETURN_FOR_CLARIFICATION",
  "REFER_TO_FRAUD_REVIEW",
  "REFER_TO_INSURER",
  "ESCALATE",
  "DEFERRED_OR_PENDING",
] as const;

export function AuthorisedClaimDecisionsPanel({
  selectedClaimId,
}: {
  selectedClaimId?: string | null;
}) {
  const queryClient = useQueryClient();
  const [activeClaimId, setActiveClaimId] = useState<string | null>(selectedClaimId ?? null);
  const [decisionType, setDecisionType] = useState<string>("DEFERRED_OR_PENDING");
  const [summary, setSummary] = useState("");
  const [justification, setJustification] = useState("");
  const [approvedInr, setApprovedInr] = useState("");
  const [policyClause, setPolicyClause] = useState("");
  const [rejectionCat, setRejectionCat] = useState("");
  const [confirmDecision, setConfirmDecision] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (selectedClaimId) {
      setActiveClaimId(selectedClaimId);
    }
  }, [selectedClaimId]);

  const queueQuery = useQuery({
    queryKey: ["staff-motor-decisions-queue"],
    queryFn: () => apiRequest<DecisionQueueResponse>("/staff/motor/decisions"),
  });

  const reviewQuery = useQuery({
    queryKey: ["staff-motor-decision-review", activeClaimId],
    queryFn: () =>
      apiRequest<DecisionReviewWorkspaceData>(`/staff/motor/claims/${activeClaimId}/decision-review`),
    enabled: Boolean(activeClaimId),
  });

  const current = reviewQuery.data?.current_decision ?? null;

  useEffect(() => {
    if (current) {
      setDecisionType(current.decision_type);
      setSummary(current.decision_summary);
      setJustification(current.decision_justification);
      setApprovedInr(
        typeof current.approved_amount_paise === "number"
          ? String(Math.round(current.approved_amount_paise / 100))
          : ""
      );
      setPolicyClause(current.policy_clause_reference ?? "");
      setRejectionCat(current.rejection_reason_category ?? "");
    }
  }, [current?.id, current?.updated_at]);

  const draftMutation = useMutation({
    mutationFn: () => {
      const parsedInr = Number(approvedInr);
      const approved_amount_paise =
        decisionType === "APPROVE" && Number.isFinite(parsedInr) && parsedInr > 0
          ? Math.round(parsedInr * 100)
          : null;
      const payload = {
        decision_type: decisionType,
        decision_summary: summary,
        decision_justification: justification,
        approved_amount_paise,
        policy_clause_reference: policyClause.trim() || null,
        rejection_reason_category: rejectionCat.trim() || null,
        customer_facing_explanation: summary.trim() || null,
      };
      if (current && ["DRAFT", "RETURNED_FOR_CLARIFICATION"].includes(current.decision_status)) {
        return apiRequest<MotorClaimDecisionItem>(`/staff/motor/decisions/${current.id}/draft`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
      }
      return apiRequest<MotorClaimDecisionItem>(`/staff/motor/claims/${activeClaimId}/decisions/draft`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
    },
    onSuccess: (saved) => {
      setMsg(`Decision draft ${saved.decision_reference} saved in PostgreSQL.`);
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-decisions-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-decision-review", activeClaimId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to save decision draft."),
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      apiRequest<MotorClaimDecisionItem>(`/staff/motor/decisions/${current?.id}/submit`, {
        method: "POST",
        body: JSON.stringify({
          confirm_decision: confirmDecision,
          decision_type: decisionType,
          decision_summary: summary,
          decision_justification: justification,
        }),
      }),
    onSuccess: (saved) => {
      setMsg(`Decision ${saved.decision_reference} recorded (${saved.decision_status}).`);
      setErr(null);
      setConfirmDecision(false);
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-decisions-queue"] });
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-decision-review", activeClaimId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Decision submission failed."),
  });

  const metrics = queueQuery.data?.metrics;
  const items = queueQuery.data?.items ?? [];
  const rw = reviewQuery.data;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Authorised Claim Decisions</CardTitle>
        <CardDescription>
          Delegated-authority claim decisions with maker-checker controls and append-only audit history.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-xs">
        {msg && <Alert>{msg}</Alert>}
        {err && <Alert variant="destructive">{err}</Alert>}

        {metrics && (
          <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
            <div className="rounded border p-2"><p className="text-muted-foreground">Pending</p><p className="text-base font-bold">{metrics.pending_decisions}</p></div>
            <div className="rounded border p-2"><p className="text-muted-foreground">Awaiting Review</p><p className="text-base font-bold">{metrics.awaiting_review}</p></div>
            <div className="rounded border p-2"><p className="text-muted-foreground">Returned</p><p className="text-base font-bold">{metrics.returned_for_clarification}</p></div>
            <div className="rounded border p-2"><p className="text-muted-foreground">Referred Insurer</p><p className="text-base font-bold">{metrics.referred_to_insurer}</p></div>
            <div className="rounded border p-2"><p className="text-muted-foreground">Recorded</p><p className="text-base font-bold">{metrics.decisions_recorded}</p></div>
            <div className="rounded border p-2"><p className="text-muted-foreground">Escalated</p><p className="text-base font-bold">{metrics.escalated_decisions}</p></div>
          </div>
        )}

        {items.length > 0 && (
          <div className="space-y-1">
            <p className="font-semibold">Submitted Assessments Ready for Decision</p>
            {items.map((item) => (
              <div key={item.assessment_id} className="flex flex-wrap items-center justify-between gap-2 rounded border p-2">
                <span>
                  <strong>{item.claim_reference}</strong> • {item.assessment_reference} ({item.policy_type ?? "motor"})
                </span>
                <div className="flex items-center gap-2">
                  <Badge variant="outline">{item.decision_status}</Badge>
                  <Button size="sm" variant="outline" onClick={() => setActiveClaimId(item.claim_id)}>
                    Open Decision Review
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}

        {rw && (
          <div className="space-y-3 border-t pt-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold">
                Decision Review • Delegated Authority Limit:{" "}
                {formatPaiseINR(rw.reviewer_authority_limit_paise)} (Maker-Checker &gt;{" "}
                {formatPaiseINR(rw.maker_checker_threshold_paise)})
              </p>
              {current && <Badge>{current.decision_reference} • {current.decision_status}</Badge>}
            </div>

            <div className="grid gap-2 sm:grid-cols-2">
              <div>
                <Label htmlFor="dec-type">Decision Type</Label>
                <select
                  id="dec-type"
                  value={decisionType}
                  onChange={(e) => setDecisionType(e.target.value)}
                  className="flex h-8 w-full rounded-md border bg-background px-2 text-xs"
                >
                  {DECISION_TYPES.map((t) => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
              </div>
              {decisionType === "APPROVE" && (
                <div>
                  <Label htmlFor="dec-amount">Approved Amount (INR)</Label>
                  <Input
                    id="dec-amount"
                    type="number"
                    value={approvedInr}
                    onChange={(e) => setApprovedInr(e.target.value)}
                    placeholder="e.g. 25000"
                  />
                </div>
              )}
            </div>

            {decisionType === "REJECT" && (
              <div className="grid gap-2 sm:grid-cols-2">
                <Input
                  placeholder="Rejection reason category..."
                  value={rejectionCat}
                  onChange={(e) => setRejectionCat(e.target.value)}
                />
                <Input
                  placeholder="Applicable policy clause reference..."
                  value={policyClause}
                  onChange={(e) => setPolicyClause(e.target.value)}
                />
              </div>
            )}

            <Input
              placeholder="Decision summary (min 10 chars)..."
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
            <textarea
              rows={2}
              className="w-full rounded-md border bg-background p-2 text-xs"
              placeholder="Detailed decision justification (min 10 chars)..."
              value={justification}
              onChange={(e) => setJustification(e.target.value)}
            />

            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" disabled={draftMutation.isPending} onClick={() => draftMutation.mutate()}>
                Save Decision Draft
              </Button>
              {current && ["DRAFT", "RETURNED_FOR_CLARIFICATION"].includes(current.decision_status) && (
                <>
                  <label className="flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={confirmDecision}
                      onChange={(e) => setConfirmDecision(e.target.checked)}
                    />
                    Confirm authorised decision
                  </label>
                  <Button
                    size="sm"
                    disabled={!confirmDecision || submitMutation.isPending}
                    onClick={() => submitMutation.mutate()}
                  >
                    Submit Decision
                  </Button>
                </>
              )}
            </div>

            {current && current.events.length > 0 && (
              <div className="space-y-1 border-t pt-2">
                <p className="font-semibold">Append-Only Decision Audit Events ({current.events.length})</p>
                {current.events.slice(0, 5).map((ev) => (
                  <p key={ev.id} className="text-muted-foreground">
                    • <strong>{ev.event_type}</strong> ({ev.previous_status ?? "-"} → {ev.new_status ?? "-"}): {ev.reason}
                  </p>
                ))}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
