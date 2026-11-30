import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, ArrowLeft, Download, FileText, RefreshCw, ShieldAlert } from "lucide-react";
import { z } from "zod";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LoadingSkeleton, SectionErrorState } from "@/components/ui/StateBlocks";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";
import { formatPaiseINR, formatShortDate } from "@/lib/formatters";
import { policyCancellationSchema, policyChangeSchema } from "@/lib/validators";
import type {
  PolicyCancellationRequestItem,
  PolicyChangeRequestItem,
  PolicyDetailResponse,
} from "@/types/insurance";

type ChangeValues = z.infer<typeof policyChangeSchema>;
type CancelValues = z.infer<typeof policyCancellationSchema>;

const COVERAGE_BADGE: Record<
  string,
  { label: string; variant: "success" | "destructive" | "warning" | "outline" }
> = {
  covered: { label: "Covered", variant: "success" },
  not_covered: { label: "Not Covered", variant: "destructive" },
  unavailable: { label: "Unavailable", variant: "warning" },
  unknown: { label: "Information Not Supplied", variant: "outline" },
  not_applicable: { label: "Not Applicable", variant: "outline" },
};

export function PolicyDetailPage() {
  const { policyId } = useParams<{ policyId: string }>();
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const userScope = authContext?.user_id || session?.user?.id || "anonymous";

  const [workflowMsg, setWorkflowMsg] = useState<string | null>(null);
  const [workflowError, setWorkflowError] = useState<string | null>(null);

  const detailQuery = useQuery({
    queryKey: ["customer-policy", userScope, policyId],
    queryFn: () => apiRequest<PolicyDetailResponse>(`/customer/policies/${policyId}`),
    enabled: Boolean(session && policyId),
  });

  const changeRequestsQuery = useQuery({
    queryKey: ["customer-policy-changes", userScope, policyId],
    queryFn: () =>
      apiRequest<PolicyChangeRequestItem[]>(`/customer/policies/${policyId}/change-requests`),
    enabled: Boolean(session && policyId),
  });

  const cancelRequestsQuery = useQuery({
    queryKey: ["customer-policy-cancellations", userScope, policyId],
    queryFn: () =>
      apiRequest<PolicyCancellationRequestItem[]>(
        `/customer/policies/${policyId}/cancellation-requests`
      ),
    enabled: Boolean(session && policyId),
  });

  const renewMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/customer/policies/${policyId}/renewal-requests`, { method: "POST" }),
    onSuccess: async (res: unknown) => {
      setWorkflowError(null);
      const r = res as { message?: string };
      setWorkflowMsg(
        r.message || "Renewal request submitted cleanly. Current policy stays unchanged until confirmed."
      );
      await queryClient.invalidateQueries({ queryKey: ["customer-policy", userScope, policyId] });
    },
    onError: (err) => {
      setWorkflowError(err instanceof ApiClientError ? err.message : "Could not request renewal.");
    },
  });

  const changeForm = useForm<ChangeValues>({
    resolver: zodResolver(policyChangeSchema),
    defaultValues: { changeType: "address_correction", proposedValue: "", notes: "" },
  });

  const changeMutation = useMutation({
    mutationFn: (vals: ChangeValues) =>
      apiRequest(`/customer/policies/${policyId}/change-requests`, {
        method: "POST",
        body: JSON.stringify({
          change_type: vals.changeType,
          proposed_data: { proposed_value: vals.proposedValue },
          notes: vals.notes || undefined,
        }),
      }),
    onSuccess: async () => {
      setWorkflowError(null);
      setWorkflowMsg("Endorsement / policy change request recorded for authorized review.");
      changeForm.reset();
      await queryClient.invalidateQueries({
        queryKey: ["customer-policy-changes", userScope, policyId],
      });
    },
    onError: (err) => {
      setWorkflowError(err instanceof ApiClientError ? err.message : "Could not submit change request.");
    },
  });

  const cancelForm = useForm<CancelValues>({
    resolver: zodResolver(policyCancellationSchema),
  });

  const cancelMutation = useMutation({
    mutationFn: (vals: CancelValues) =>
      apiRequest(`/customer/policies/${policyId}/cancellation-requests`, {
        method: "POST",
        body: JSON.stringify({
          cancellation_reason: vals.cancellationReason,
          terms_acknowledged: vals.termsAcknowledged,
        }),
      }),
    onSuccess: async () => {
      setWorkflowError(null);
      setWorkflowMsg(
        "Cancellation request recorded for insurer review. Your policy remains active until insurer confirmation."
      );
      cancelForm.reset();
      await queryClient.invalidateQueries({
        queryKey: ["customer-policy-cancellations", userScope, policyId],
      });
    },
    onError: (err) => {
      setWorkflowError(err instanceof ApiClientError ? err.message : "Could not submit cancellation.");
    },
  });

  const handleDownloadDoc = async (docId: string) => {
    setWorkflowError(null);
    try {
      const dl = await apiRequest<{ download_url: string }>(
        `/customer/policies/${policyId}/documents/${docId}`
      );
      window.open(dl.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setWorkflowError(
        err instanceof ApiClientError ? err.message : "Failed to generate signed document URL."
      );
    }
  };

  const detail = detailQuery.data;
  const changeList = Array.isArray(changeRequestsQuery.data) ? changeRequestsQuery.data : [];
  const cancelList = Array.isArray(cancelRequestsQuery.data) ? cancelRequestsQuery.data : [];
  const isCancelled = detail?.policy.status === "cancelled";

  return (
    <AppShell title="Policy Details & Coverage">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Button asChild variant="ghost" size="sm">
            <Link to="/policies">
              <ArrowLeft className="h-4 w-4" />
              Back to Policies
            </Link>
          </Button>
          {detail && !isCancelled && (
            <Button
              size="sm"
              disabled={renewMutation.isPending}
              onClick={() => renewMutation.mutate()}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              {renewMutation.isPending ? "Submitting..." : "Request Policy Renewal"}
            </Button>
          )}
        </div>

        {workflowError && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertDescription>{workflowError}</AlertDescription>
          </Alert>
        )}
        {workflowMsg && (
          <Alert variant="info">
            <AlertDescription>{workflowMsg}</AlertDescription>
          </Alert>
        )}

        {detailQuery.isLoading ? (
          <LoadingSkeleton className="h-72 w-full" />
        ) : detailQuery.isError || !detail ? (
          <SectionErrorState
            message={
              detailQuery.error instanceof ApiClientError
                ? detailQuery.error.message
                : "Could not load policy details."
            }
            onRetry={() => void detailQuery.refetch()}
          />
        ) : (
          <div className="space-y-6">
            {/* Header & Financial Summary */}
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle className="text-xl">
                      {detail.policy.insurer_name}{" "}
                      <span className="font-mono text-sm text-muted-foreground">
                        {detail.policy.masked_policy_number}
                      </span>
                    </CardTitle>
                    <CardDescription>{detail.policy.vehicle_display}</CardDescription>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant={detail.policy.status === "active" ? "success" : "warning"}>
                      Status: {detail.policy.status.replaceAll("_", " ")}
                    </Badge>
                    <Badge variant="outline">
                      Verify: {detail.policy.verification_status.replaceAll("_", " ")}
                    </Badge>
                    <Badge variant="outline">
                      Source: {detail.policy.information_source.replaceAll("_", " ")}
                    </Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-4 border-t pt-4 text-xs sm:grid-cols-4 lg:grid-cols-6">
                <div>
                  <p className="text-muted-foreground">IDV</p>
                  <p className="font-mono font-semibold">{formatPaiseINR(detail.policy.idv_paise)}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">Total Premium</p>
                  <p className="font-mono font-semibold">
                    {formatPaiseINR(detail.policy.total_premium_paise)}
                  </p>
                </div>
                <div>
                  <p className="text-muted-foreground">Compulsory Deductible</p>
                  <p className="font-mono font-medium">
                    {formatPaiseINR(detail.policy.compulsory_deductible_paise)}
                  </p>
                </div>
                <div>
                  <p className="text-muted-foreground">Voluntary Deductible</p>
                  <p className="font-mono font-medium">
                    {formatPaiseINR(detail.policy.voluntary_deductible_paise)}
                  </p>
                </div>
                <div>
                  <p className="text-muted-foreground">No-Claim Bonus (NCB)</p>
                  <p className="font-mono font-medium">
                    {detail.policy.ncb_percentage !== null
                      ? `${detail.policy.ncb_percentage}%`
                      : "Not supplied"}
                  </p>
                </div>
                <div>
                  <p className="text-muted-foreground">Effective Period</p>
                  <p className="font-medium">
                    {formatShortDate(detail.policy.effective_from)} &ndash;{" "}
                    {formatShortDate(detail.policy.effective_to)}
                  </p>
                </div>
              </CardContent>
            </Card>

            {/* Coverages, Add-ons & Exclusions */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Coverages &amp; Limits</CardTitle>
                  <CardDescription>
                    Missing fields are labeled &ldquo;Information Not Supplied&rdquo; rather than
                    assumed covered or excluded.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2.5 text-xs">
                  {detail.coverages.length === 0 ? (
                    <p className="text-muted-foreground">
                      No structured clause-level coverages recorded for this policy yet.
                    </p>
                  ) : (
                    detail.coverages.map((c) => {
                      const b = COVERAGE_BADGE[c.availability_state] ?? {
                        label: c.availability_state,
                        variant: "outline" as const,
                      };
                      return (
                        <div key={c.id} className="rounded border p-3">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold">{c.coverage_name}</span>
                            <Badge variant={b.variant}>{b.label}</Badge>
                          </div>
                          {c.clause_reference && (
                            <p className="mt-1 text-[11px] text-muted-foreground">
                              Clause Ref: {c.clause_reference}
                            </p>
                          )}
                          {c.sum_insured_paise !== null && (
                            <p className="mt-1 font-mono text-muted-foreground">
                              Limit: {formatPaiseINR(c.sum_insured_paise)}
                            </p>
                          )}
                        </div>
                      );
                    })
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Exclusions &amp; Add-ons</CardTitle>
                  <CardDescription>Verified exclusions and optional policy riders.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 text-xs">
                  <div>
                    <p className="mb-2 font-semibold">Add-ons</p>
                    {detail.addons.length === 0 ? (
                      <p className="text-muted-foreground">No add-ons recorded.</p>
                    ) : (
                      <ul className="space-y-1.5">
                        {detail.addons.map((a) => (
                          <li key={a.id} className="rounded border px-3 py-2">
                            <span className="font-medium uppercase">{a.addon_type.replaceAll("_", " ")}</span>
                            : {a.description}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <div>
                    <p className="mb-2 font-semibold">Policy Exclusions</p>
                    {detail.exclusions.length === 0 ? (
                      <p className="text-muted-foreground">
                        No structured exclusions supplied yet; consult your official insurer PDF.
                      </p>
                    ) : (
                      <ul className="space-y-1.5">
                        {detail.exclusions.map((ex) => (
                          <li key={ex.id} className="flex items-start gap-2 rounded border px-3 py-2">
                            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 text-amber-600 shrink-0" />
                            <span>{ex.description}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* Policy Documents */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Policy Documents</CardTitle>
                <CardDescription>
                  Private signed downloads expire in 180 seconds. Uploaded summaries are clearly
                  distinguished from official insurer contracts.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {detail.documents.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    No policy schedule or endorsement PDFs available yet.
                  </p>
                ) : (
                  <ul className="divide-y rounded border">
                    {detail.documents.map((d) => (
                      <li
                        key={d.id}
                        className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                      >
                        <div className="flex items-center gap-2.5">
                          <FileText className="h-4 w-4 text-primary" />
                          <div>
                            <p className="font-medium">
                              {d.original_filename} (v{d.version})
                            </p>
                            <div className="mt-0.5 flex flex-wrap gap-1.5">
                              <Badge variant={d.is_official_contract ? "success" : "warning"}>
                                {d.is_official_contract ? "Official Insurer Contract" : "Summary Only"}
                              </Badge>
                              <Badge variant="outline">{d.document_type.replaceAll("_", " ")}</Badge>
                            </div>
                          </div>
                        </div>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void handleDownloadDoc(d.id)}
                        >
                          <Download className="h-3.5 w-3.5" aria-hidden="true" />
                          Download PDF
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>

            {/* Change Request & Cancellation Request Workflows */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Request Permitted Policy Change</CardTitle>
                  <CardDescription>
                    Submit an endorsement request (verified premium/IDV/status terms cannot be edited
                    directly by customers).
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <form
                    onSubmit={changeForm.handleSubmit((vals) => changeMutation.mutate(vals))}
                    className="space-y-3 text-xs"
                  >
                    <div className="space-y-1">
                      <Label htmlFor="changeType">Change Category</Label>
                      <select
                        id="changeType"
                        {...changeForm.register("changeType")}
                        className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-xs"
                      >
                        <option value="address_correction">Address Correction</option>
                        <option value="contact_correction">Contact Details Correction</option>
                        <option value="vehicle_detail_correction">Vehicle Detail Correction</option>
                        <option value="nominee_update">Nominee Update</option>
                      </select>
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="proposedValue">Proposed Correction Details *</Label>
                      <Input id="proposedValue" {...changeForm.register("proposedValue")} />
                      {changeForm.formState.errors.proposedValue && (
                        <p className="text-destructive">
                          {changeForm.formState.errors.proposedValue.message}
                        </p>
                      )}
                    </div>
                    <Button type="submit" size="sm" disabled={changeMutation.isPending || isCancelled}>
                      Submit Endorsement Request
                    </Button>
                  </form>
                  {changeList.length > 0 && (
                    <ul className="mt-4 space-y-1.5 border-t pt-3 text-xs">
                      {changeList.map((ch) => (
                        <li key={ch.id} className="flex items-center justify-between rounded border px-2.5 py-1.5">
                          <span className="capitalize">{ch.change_type.replaceAll("_", " ")}</span>
                          <Badge variant="outline">{ch.request_status.replaceAll("_", " ")}</Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Request Policy Cancellation</CardTitle>
                  <CardDescription>
                    Submitting a request initiates insurer review; your policy remains active until
                    officially cancelled. Refund amounts depend strictly on insurer confirmation.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <form
                    onSubmit={cancelForm.handleSubmit((vals) => cancelMutation.mutate(vals))}
                    className="space-y-3 text-xs"
                  >
                    <div className="space-y-1">
                      <Label htmlFor="cancellationReason">Reason for Cancellation *</Label>
                      <Input
                        id="cancellationReason"
                        placeholder="e.g., Vehicle sold with Form 29/30 transfer completed"
                        {...cancelForm.register("cancellationReason")}
                      />
                      {cancelForm.formState.errors.cancellationReason && (
                        <p className="text-destructive">
                          {cancelForm.formState.errors.cancellationReason.message}
                        </p>
                      )}
                    </div>
                    <label className="flex items-start gap-2 text-muted-foreground cursor-pointer">
                      <input type="checkbox" {...cancelForm.register("termsAcknowledged")} />
                      <span>
                        I understand cancellation and any refund take effect only after insurer
                        confirmation.
                      </span>
                    </label>
                    {cancelForm.formState.errors.termsAcknowledged && (
                      <p className="text-destructive">
                        {cancelForm.formState.errors.termsAcknowledged.message}
                      </p>
                    )}
                    <Button
                      type="submit"
                      size="sm"
                      variant="destructive"
                      disabled={cancelMutation.isPending || isCancelled}
                    >
                      Submit Cancellation Request
                    </Button>
                  </form>
                  {cancelList.length > 0 && (
                    <ul className="mt-4 space-y-1.5 border-t pt-3 text-xs">
                      {cancelList.map((cr) => (
                        <li key={cr.id} className="flex items-center justify-between rounded border px-2.5 py-1.5">
                          <span className="truncate pr-2">{cr.cancellation_reason}</span>
                          <Badge variant="outline">
                            {cr.request_status.replaceAll("_", " ")} &middot; Refund:{" "}
                            {cr.refund_status}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
