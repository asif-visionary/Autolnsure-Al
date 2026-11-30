import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  FileCheck2,
  Info,
  Loader2,
  Sparkles,
  Upload,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR, formatShortDate } from "@/lib/formatters";
import type { ClaimDocumentChecklist, ClaimPrediction } from "@/types/documents";

function checklistBadgeVariant(status: string): "default" | "secondary" | "destructive" | "outline" {
  if (status === "accepted" || status === "uploaded") return "default";
  if (status === "missing" || status === "rejected" || status === "additional_information_required") {
    return "destructive";
  }
  return "secondary";
}

export function ClaimIntelligenceSection({ claimId }: { claimId: string }) {
  const qc = useQueryClient();
  const [predError, setPredError] = useState<string | null>(null);

  const checklistQuery = useQuery({
    queryKey: ["claim-document-checklist", claimId],
    queryFn: () => apiRequest<ClaimDocumentChecklist>(`/customer/claims/${claimId}/document-checklist`),
    enabled: Boolean(claimId),
  });

  const predictionsQuery = useQuery({
    queryKey: ["claim-predictions", claimId],
    queryFn: () => apiRequest<ClaimPrediction[]>(`/customer/claims/${claimId}/predictions`),
    enabled: Boolean(claimId),
  });

  const generatePredictionMutation = useMutation({
    mutationFn: () =>
      apiRequest<ClaimPrediction>(`/customer/claims/${claimId}/predictions/claim-amount`, {
        method: "POST",
      }),
    onSuccess: () => {
      setPredError(null);
      void qc.invalidateQueries({ queryKey: ["claim-predictions", claimId] });
    },
    onError: (err) => {
      setPredError(err instanceof Error ? err.message : "Unable to generate AI estimate right now.");
    },
  });

  const latestPred =
    Array.isArray(predictionsQuery.data) && predictionsQuery.data.length > 0
      ? predictionsQuery.data[0]
      : null;

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {/* Dynamic Missing Document Checklist */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FileCheck2 className="h-4 w-4 text-primary" /> Required & Optional Document Checklist
          </CardTitle>
          <CardDescription>
            {checklistQuery.data
              ? `${checklistQuery.data.satisfied_required_count} of ${checklistQuery.data.total_required_count} required items satisfied`
              : "Checking claim document requirements..."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2.5 text-xs">
          {checklistQuery.isLoading ? (
            <p className="text-muted-foreground">Loading document checklist...</p>
          ) : checklistQuery.isError ? (
            <p className="text-destructive">Unable to load document checklist right now.</p>
          ) : Array.isArray(checklistQuery.data?.items) && checklistQuery.data.items.length > 0 ? (
            checklistQuery.data.items.map((item) => (
              <div key={item.id} className="rounded border p-2.5 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">
                    {item.title}{" "}
                    <span className="text-muted-foreground">
                      ({item.required ? "Required" : "Optional"})
                    </span>
                  </span>
                  <Badge variant={checklistBadgeVariant(item.status)}>
                    {item.status.replaceAll("_", " ")}
                  </Badge>
                </div>
                <p className="text-muted-foreground">{item.reason}</p>
                {(item.status === "missing" || item.status === "rejected" || item.status === "review_required") && (
                  <div className="pt-1">
                    <Link
                      to="/documents"
                      className="inline-flex items-center gap-1 font-medium text-primary underline"
                    >
                      <Upload className="h-3 w-3" /> Upload in Document Vault
                    </Link>
                  </div>
                )}
              </div>
            ))
          ) : (
            <p className="text-muted-foreground">No specific document requirements recorded.</p>
          )}
        </CardContent>
      </Card>

      {/* AI Indicative Claim Amount Prediction Card */}
      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-2 space-y-0">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Sparkles className="h-4 w-4 text-primary" /> AI Indicative Claim Estimate
            </CardTitle>
            <CardDescription>
              Machine learning estimate based on supplied claim & vehicle details.
            </CardDescription>
          </div>
          <Button
            size="sm"
            variant="outline"
            disabled={generatePredictionMutation.isPending}
            onClick={() => generatePredictionMutation.mutate()}
          >
            {generatePredictionMutation.isPending ? (
              <>
                <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" /> Estimating...
              </>
            ) : latestPred ? (
              "Refresh Estimate"
            ) : (
              "Generate Estimate"
            )}
          </Button>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {predError && (
            <Alert variant="destructive">
              <AlertCircle className="h-4 w-4" />
              <AlertDescription>{predError}</AlertDescription>
            </Alert>
          )}

          {predictionsQuery.isLoading ? (
            <p className="text-muted-foreground">Loading AI prediction history...</p>
          ) : !latestPred ? (
            <div className="rounded border border-dashed p-4 text-center text-muted-foreground">
              No indicative estimate generated yet. Click "Generate Estimate" to run the validated model.
            </div>
          ) : latestPred.prediction_status === "unavailable" || latestPred.prediction_status === "failed" ? (
            <Alert>
              <Info className="h-4 w-4" />
              <AlertTitle>AI Estimate Unavailable</AlertTitle>
              <AlertDescription>{latestPred.customer_readable_summary}</AlertDescription>
            </Alert>
          ) : (
            <>
              <div className="rounded-lg border bg-muted/30 p-3 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-muted-foreground">Indicative Estimated Amount</span>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="secondary">AI Indicative Only</Badge>
                    {latestPred.is_stale && <Badge variant="destructive">Claim Updated — Refresh Recommended</Badge>}
                  </div>
                </div>
                <p className="text-2xl font-bold tracking-tight">
                  {latestPred.predicted_amount_paise !== null
                    ? formatPaiseINR(latestPred.predicted_amount_paise)
                    : "Unavailable"}
                </p>
                {latestPred.lower_estimate_paise !== null && latestPred.upper_estimate_paise !== null && (
                  <p className="text-muted-foreground">
                    Estimated 80% uncertainty range:{" "}
                    <span className="font-medium text-foreground">
                      {formatPaiseINR(latestPred.lower_estimate_paise)} –{" "}
                      {formatPaiseINR(latestPred.upper_estimate_paise)}
                    </span>
                  </p>
                )}
                <p className="text-[11px] text-muted-foreground">
                  Model: {latestPred.model_version ?? "—"} ({latestPred.algorithm ?? "—"}) ·{" "}
                  {latestPred.predicted_at ? formatShortDate(latestPred.predicted_at) : ""}
                </p>
              </div>

              <div className="space-y-1.5">
                <p className="font-medium">Explanation</p>
                <p className="text-muted-foreground">{latestPred.customer_readable_summary}</p>
                {latestPred.top_factors.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {latestPred.top_factors.map((f) => (
                      <Badge key={f.feature_name} variant="outline" className="text-[11px]">
                        <CheckCircle2 className="mr-1 h-3 w-3 text-primary" />
                        {f.customer_label}
                      </Badge>
                    ))}
                  </div>
                )}
              </div>

              <Alert>
                <Info className="h-4 w-4" />
                <AlertDescription className="text-[11px] leading-relaxed">
                  {latestPred.disclaimer}
                </AlertDescription>
              </Alert>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
