import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import type { MotorMLCombinedResults } from "@/types/motorMl";

export function MotorClaimMLPanel({ claimId }: { claimId: string }) {
  const queryClient = useQueryClient();
  const [reviewOutcome, setReviewOutcome] = useState<
    "acknowledged" | "verified" | "missing_info_requested" | "escalated_to_fraud" | "overridden_for_assessment"
  >("acknowledged");
  const [reviewNotes, setReviewNotes] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const mlQuery = useQuery({
    queryKey: ["staff-motor-ml-results", claimId],
    queryFn: () => apiRequest<MotorMLCombinedResults>(`/motor/claims/${claimId}/ml-results`),
  });

  const runMutation = useMutation({
    mutationFn: (forceReprocess: boolean) =>
      apiRequest(`/motor/claims/${claimId}/ml-process?execute_now=true`, {
        method: "POST",
        body: JSON.stringify({ force_reprocess: forceReprocess }),
      }),
    onSuccess: () => {
      setMsg("Motor ML assessment executed.");
      setErr(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-ml-results", claimId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "ML inference failed."),
  });

  const reviewMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/staff/motor/claims/${claimId}/ml-review`, {
        method: "POST",
        body: JSON.stringify({
          ml_result_type: "combined",
          review_outcome: reviewOutcome,
          review_notes: reviewNotes.trim() || "Reviewed by staff",
        }),
      }),
    onSuccess: () => {
      setMsg("Human ML review recorded in audit history.");
      setErr(null);
      setReviewNotes("");
      void queryClient.invalidateQueries({ queryKey: ["staff-motor-ml-results", claimId] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to record review."),
  });

  const data = mlQuery.data;

  return (
    <div className="space-y-3 rounded-md border p-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-semibold">Motor Claim ML Assessment</p>
          <p className="text-muted-foreground">
            {data?.advisory_label ?? "AI-generated assessment — human review required."}
          </p>
        </div>
        <Button
          size="sm"
          variant="outline"
          disabled={runMutation.isPending}
          onClick={() => runMutation.mutate(Boolean(data?.latest_job))}
        >
          {data?.latest_job ? "Re-run ML Assessment" : "Run ML Assessment"}
        </Button>
      </div>

      {msg && <Alert>{msg}</Alert>}
      {err && <Alert variant="destructive">{err}</Alert>}

      {data?.latest_job && (
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="secondary">Job: {data.latest_job.job_status}</Badge>
          {data.latest_job.safe_error_message && (
            <span className="text-destructive">{data.latest_job.safe_error_message}</span>
          )}
        </div>
      )}

      {data && (data.prediction || data.fraud_assessment || data.reserve_estimate) && (
        <div className="grid gap-2 md:grid-cols-3">
          <div className="rounded border p-2 space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Claim Prediction</span>
              <Badge variant="outline">{data.prediction?.execution_status ?? "N/A"}</Badge>
            </div>
            <p>
              Predicted:{" "}
              {typeof data.prediction?.predicted_claim_amount_paise === "number"
                ? formatPaiseINR(data.prediction.predicted_claim_amount_paise)
                : "Unavailable"}
            </p>
            {typeof data.prediction?.lower_estimate_paise === "number" &&
              typeof data.prediction?.upper_estimate_paise === "number" && (
                <p className="text-muted-foreground">
                  Band: {formatPaiseINR(data.prediction.lower_estimate_paise)} –{" "}
                  {formatPaiseINR(data.prediction.upper_estimate_paise)}
                </p>
              )}
            <p className="text-muted-foreground">Model: {data.prediction?.model_version ?? "-"}</p>
          </div>

          <div className="rounded border p-2 space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Fraud Risk</span>
              <Badge variant={data.fraud_assessment?.risk_category === "HIGH" || data.fraud_assessment?.risk_category === "CRITICAL" ? "destructive" : "secondary"}>
                {data.fraud_assessment?.risk_category ?? "LOW"}
              </Badge>
            </div>
            <p>
              Score:{" "}
              {typeof data.fraud_assessment?.risk_score === "number"
                ? data.fraud_assessment.risk_score.toFixed(2)
                : "Unavailable"}{" "}
              ({data.fraud_assessment?.score_type ?? "indicator"})
            </p>
            <p className="text-muted-foreground">
              Review: {data.fraud_assessment?.human_review_status ?? "pending"}
            </p>
            <p className="text-muted-foreground">Model: {data.fraud_assessment?.model_version ?? "-"}</p>
          </div>

          <div className="rounded border p-2 space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Reserve Estimate</span>
              <Badge variant="outline">{data.reserve_estimate?.execution_status ?? "N/A"}</Badge>
            </div>
            <p>
              Reserve:{" "}
              {typeof data.reserve_estimate?.estimated_reserve_paise === "number"
                ? formatPaiseINR(data.reserve_estimate.estimated_reserve_paise)
                : "Unavailable"}
            </p>
            <p className="text-muted-foreground">
              Method: {data.reserve_estimate?.estimation_method ?? "-"} (
              {data.reserve_estimate?.methodology_version ?? "-"})
            </p>
          </div>
        </div>
      )}

      <div className="space-y-2 border-t pt-2">
        <Label htmlFor="ml-review-outcome">Human Assessment Outcome</Label>
        <div className="grid gap-2 sm:grid-cols-3">
          <select
            id="ml-review-outcome"
            value={reviewOutcome}
            onChange={(e) =>
              setReviewOutcome(
                e.target.value as
                  | "acknowledged"
                  | "verified"
                  | "missing_info_requested"
                  | "escalated_to_fraud"
                  | "overridden_for_assessment"
              )
            }
            className="flex h-9 w-full rounded-md border bg-background px-2 text-xs"
          >
            <option value="acknowledged">Acknowledged</option>
            <option value="verified">Verified</option>
            <option value="missing_info_requested">Request Missing Info</option>
            <option value="escalated_to_fraud">Escalate to Fraud</option>
            <option value="overridden_for_assessment">Override for Assessment</option>
          </select>
          <Input
            placeholder="Assessment review notes..."
            value={reviewNotes}
            onChange={(e) => setReviewNotes(e.target.value)}
          />
          <Button
            size="sm"
            disabled={reviewMutation.isPending || reviewNotes.trim().length < 3}
            onClick={() => reviewMutation.mutate()}
          >
            Record ML Review
          </Button>
        </div>
        {(data?.review_history ?? []).length > 0 && (
          <div className="space-y-1 pt-1">
            {data?.review_history.slice(0, 3).map((rv) => (
              <p key={rv.id} className="text-muted-foreground">
                • <strong>{rv.review_outcome}</strong>: {rv.review_notes}
              </p>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
