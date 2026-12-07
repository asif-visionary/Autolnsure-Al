import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  CreditCard,
  FileCheck2,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiClientError, apiRequest } from "@/lib/api";

interface CurrencyTotal {
  currency: string;
  authorised_amount_paise: number;
  pending_approval_paise: number;
  initiated_or_processing_paise: number;
  paid_amount_paise: number;
  outstanding_amount_paise: number;
}

interface FinanceOverviewResponse {
  generated_at: string;
  reporting_period: string;
  eligible_queue_count: number;
  pending_approval_count: number;
  processing_payments_count: number;
  settled_count: number;
  failed_or_returned_count: number;
  unreconciled_items_count: number;
  discrepancy_items_count: number;
  totals_by_currency: CurrencyTotal[];
}

interface FinanceQueueItem {
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  customer_id: string;
  decision_id: string | null;
  decision_reference: string | null;
  authorised_amount_paise: number;
  paid_amount_paise: number;
  outstanding_amount_paise: number;
  currency: string;
  eligibility_status: string;
  eligibility_reason: string;
  settlement_id: string | null;
  settlement_reference: string | null;
  settlement_status: string | null;
  beneficiary_verification_status: string | null;
}

interface BeneficiaryItem {
  id: string;
  beneficiary_reference: string;
  claim_id: string;
  insurance_type: string;
  destination_type: string;
  account_holder_name: string;
  masked_account_number: string;
  bank_code_or_ifsc: string;
  verification_status: string;
}

interface FinanceSettlementItem {
  id: string;
  settlement_reference: string;
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  decision_reference: string | null;
  beneficiary_id: string;
  settlement_type: string;
  authorised_amount_paise: number;
  net_payable_paise: number;
  paid_amount_paise: number;
  outstanding_amount_paise: number;
  currency: string;
  payment_provider: string;
  settlement_status: string;
  prepared_by_id: string;
  approved_by_id: string | null;
}

interface FinancePaymentAttemptItem {
  id: string;
  payment_reference: string;
  settlement_id: string;
  provider: string;
  provider_reference: string | null;
  utr_reference: string | null;
  requested_amount_paise: number;
  currency: string;
  attempt_status: string;
  safe_failure_reason: string | null;
  initiated_at: string;
}

interface FinanceAuditEventItem {
  id: string;
  action: string;
  actor_role: string;
  previous_state: string | null;
  new_state: string | null;
  reason: string;
  occurred_at: string;
}

interface FinanceSettlementDetailResponse {
  settlement: FinanceSettlementItem;
  beneficiary: BeneficiaryItem;
  payment_attempts: FinancePaymentAttemptItem[];
  audit_events: FinanceAuditEventItem[];
}

interface ReconciliationBatchItem {
  id: string;
  batch_reference: string;
  provider: string;
  source_type: string;
  source_period: string;
  total_source_records: number;
  total_matched: number;
  total_unmatched: number;
  total_discrepancies: number;
  reconciliation_status: string;
}

interface ReconciliationItemResponse {
  id: string;
  external_reference: string;
  utr_reference: string | null;
  external_amount_paise: number;
  external_currency: string;
  external_status: string;
  match_status: string;
  discrepancy_reason: string | null;
}

interface ReconciliationBatchDetailResponse {
  batch: ReconciliationBatchItem;
  items: ReconciliationItemResponse[];
}

function formatMoney(paise: number, currency = "INR"): string {
  return `${currency} ${(paise / 100).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function FinanceSettlementWorkspace() {
  const queryClient = useQueryClient();
  const [insuranceFilter, setInsuranceFilter] = useState("all");
  const [selectedSettlementId, setSelectedSettlementId] = useState<string | null>(null);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Beneficiary form
  const [benClaimId, setBenClaimId] = useState("");
  const [benInsType, setBenInsType] = useState("motor");
  const [benDestType, setBenDestType] = useState("policyholder");
  const [benHolder, setBenHolder] = useState("");
  const [benAccount, setBenAccount] = useState("");
  const [benIfsc, setBenIfsc] = useState("HDFC0001234");

  const overviewQuery = useQuery<FinanceOverviewResponse>({
    queryKey: ["finance-overview"],
    queryFn: () => apiRequest<FinanceOverviewResponse>("/finance/overview"),
  });

  const queueQuery = useQuery<FinanceQueueItem[]>({
    queryKey: ["finance-queue", insuranceFilter],
    queryFn: () =>
      apiRequest<FinanceQueueItem[]>(`/finance/queue?insurance_type=${insuranceFilter}`),
  });

  const beneficiariesQuery = useQuery<BeneficiaryItem[]>({
    queryKey: ["finance-beneficiaries"],
    queryFn: () => apiRequest<BeneficiaryItem[]>("/finance/beneficiaries"),
  });

  const settlementsQuery = useQuery<FinanceSettlementItem[]>({
    queryKey: ["finance-settlements", insuranceFilter],
    queryFn: () =>
      apiRequest<FinanceSettlementItem[]>(
        `/finance/settlements?insurance_type=${insuranceFilter}`
      ),
  });

  const paymentsQuery = useQuery<FinancePaymentAttemptItem[]>({
    queryKey: ["finance-payments"],
    queryFn: () => apiRequest<FinancePaymentAttemptItem[]>("/finance/payments"),
  });

  const batchesQuery = useQuery<ReconciliationBatchItem[]>({
    queryKey: ["finance-recon-batches"],
    queryFn: () => apiRequest<ReconciliationBatchItem[]>("/finance/reconciliation/batches"),
  });

  const settlementDetailQuery = useQuery<FinanceSettlementDetailResponse>({
    queryKey: ["finance-settlement-detail", selectedSettlementId],
    enabled: Boolean(selectedSettlementId),
    queryFn: () =>
      apiRequest<FinanceSettlementDetailResponse>(
        `/finance/settlements/${selectedSettlementId}`
      ),
  });

  const batchDetailQuery = useQuery<ReconciliationBatchDetailResponse>({
    queryKey: ["finance-recon-batch-detail", selectedBatchId],
    enabled: Boolean(selectedBatchId),
    queryFn: () =>
      apiRequest<ReconciliationBatchDetailResponse>(
        `/finance/reconciliation/batches/${selectedBatchId}`
      ),
  });

  const refreshAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["finance-overview"] });
    void queryClient.invalidateQueries({ queryKey: ["finance-queue"] });
    void queryClient.invalidateQueries({ queryKey: ["finance-beneficiaries"] });
    void queryClient.invalidateQueries({ queryKey: ["finance-settlements"] });
    void queryClient.invalidateQueries({ queryKey: ["finance-payments"] });
    void queryClient.invalidateQueries({ queryKey: ["finance-recon-batches"] });
    void queryClient.invalidateQueries({ queryKey: ["finance-settlement-detail"] });
    void queryClient.invalidateQueries({ queryKey: ["finance-recon-batch-detail"] });
  };

  const handleSuccess = (message: string) => {
    setErrorMsg(null);
    setStatusMsg(message);
    refreshAll();
  };

  const handleError = (err: unknown) => {
    setStatusMsg(null);
    setErrorMsg(err instanceof ApiClientError ? err.message : "Finance action failed.");
  };

  const createBenMutation = useMutation({
    mutationFn: () =>
      apiRequest<BeneficiaryItem>("/finance/beneficiaries", {
        method: "POST",
        body: JSON.stringify({
          claim_id: benClaimId.trim(),
          insurance_type: benInsType,
          destination_type: benDestType,
          account_holder_name: benHolder.trim(),
          account_number: benAccount.trim(),
          bank_code_or_ifsc: benIfsc.trim(),
        }),
      }),
    onSuccess: (b) => handleSuccess(`Added beneficiary ${b.beneficiary_reference} (${b.masked_account_number}).`),
    onError: handleError,
  });

  const verifyBenMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "VERIFIED" | "REJECTED" }) =>
      apiRequest<BeneficiaryItem>(`/finance/beneficiaries/${id}/verify`, {
        method: "POST",
        body: JSON.stringify({ verification_status: status, notes: `Finance ${status}` }),
      }),
    onSuccess: (b) => handleSuccess(`Beneficiary ${b.beneficiary_reference} marked ${b.verification_status}.`),
    onError: handleError,
  });

  const settlementActionMutation = useMutation({
    mutationFn: ({
      id,
      action,
      reason,
    }: {
      id: string;
      action: "submit" | "approve" | "reject";
      reason?: string;
    }) =>
      apiRequest<FinanceSettlementItem>(`/finance/settlements/${id}/${action}`, {
        method: "POST",
        body: action === "submit" ? undefined : JSON.stringify({ reason: reason ?? "Reviewed by Finance" }),
      }),
    onSuccess: (s) => handleSuccess(`Settlement ${s.settlement_reference} is now ${s.settlement_status}.`),
    onError: handleError,
  });

  const initiatePaymentMutation = useMutation({
    mutationFn: (settlementId: string) =>
      apiRequest<FinancePaymentAttemptItem>(
        `/finance/settlements/${settlementId}/initiate-payment`,
        {
          method: "POST",
          body: JSON.stringify({
            idempotency_key: `ui-${settlementId}-${Date.now()}`,
          }),
        }
      ),
    onSuccess: (p) =>
      handleSuccess(
        `Payment ${p.payment_reference} initiated (${p.attempt_status}). Awaiting authoritative provider confirmation.`
      ),
    onError: handleError,
  });

  const runReconMutation = useMutation({
    mutationFn: (batchId: string) =>
      apiRequest<ReconciliationBatchDetailResponse>(
        `/finance/reconciliation/batches/${batchId}/run`,
        { method: "POST" }
      ),
    onSuccess: (res) =>
      handleSuccess(
        `Batch ${res.batch.batch_reference} reconciled: ${res.batch.total_matched} matched, ${res.batch.total_discrepancies} discrepancies.`
      ),
    onError: handleError,
  });

  const overview = overviewQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Claim Settlement, Payouts & Reconciliation
          </h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Authorised settlement queue, maker-checker approvals, idempotent payouts, and provider reconciliation.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select value={insuranceFilter} onValueChange={setInsuranceFilter}>
            <SelectTrigger className="w-36" aria-label="Insurance Module Filter">
              <SelectValue placeholder="Module" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All Modules</SelectItem>
              <SelectItem value="motor">Motor</SelectItem>
              <SelectItem value="health">Health</SelectItem>
              <SelectItem value="life">Life</SelectItem>
            </SelectContent>
          </Select>
          <Button variant="outline" size="sm" onClick={refreshAll}>
            <RefreshCw className="mr-1.5 h-4 w-4" />
            Refresh
          </Button>
        </div>
      </div>

      {statusMsg && (
        <Alert>
          <CheckCircle2 className="h-4 w-4" />
          <AlertTitle>Finance Update</AlertTitle>
          <AlertDescription>{statusMsg}</AlertDescription>
        </Alert>
      )}
      {errorMsg && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>Action Blocked</AlertTitle>
          <AlertDescription>{errorMsg}</AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Eligible Queue</CardTitle>
            <FileCheck2 className="h-4 w-4 text-blue-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{overview?.eligible_queue_count ?? "..."}</div>
            <p className="text-xs text-slate-500">
              {overview?.pending_approval_count ?? 0} pending maker-checker approval
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Processing Payouts</CardTitle>
            <Clock className="h-4 w-4 text-amber-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{overview?.processing_payments_count ?? "..."}</div>
            <p className="text-xs text-slate-500">
              {overview?.failed_or_returned_count ?? 0} failed / returned
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Verified Settled</CardTitle>
            <CreditCard className="h-4 w-4 text-emerald-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{overview?.settled_count ?? "..."}</div>
            <p className="text-xs text-slate-500">
              {overview?.totals_by_currency?.[0]
                ? `Paid: ${formatMoney(overview.totals_by_currency[0].paid_amount_paise, overview.totals_by_currency[0].currency)}`
                : "No verified payouts yet"}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium">Reconciliation Queue</CardTitle>
            <ShieldCheck className="h-4 w-4 text-rose-600" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{overview?.discrepancy_items_count ?? "..."}</div>
            <p className="text-xs text-slate-500">
              {overview?.unreconciled_items_count ?? 0} unmatched items
            </p>
          </CardContent>
        </Card>
      </div>

      <Tabs defaultValue="queue" className="space-y-4">
        <TabsList className="flex flex-wrap">
          <TabsTrigger value="queue">Settlement Queue</TabsTrigger>
          <TabsTrigger value="settlements">Settlement Instructions</TabsTrigger>
          <TabsTrigger value="beneficiaries">Beneficiaries</TabsTrigger>
          <TabsTrigger value="payments">Payout Attempts</TabsTrigger>
          <TabsTrigger value="reconciliation">Reconciliation</TabsTrigger>
        </TabsList>

        <TabsContent value="queue">
          <Card>
            <CardHeader>
              <CardTitle>Authorised Settlement Queue</CardTitle>
              <CardDescription>
                Claims with verified authorised decisions eligible for settlement preparation.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {(queueQuery.data ?? []).length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">
                  No authorised claims currently in the Finance settlement queue.
                </p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Claim Ref</th>
                      <th className="py-2 pr-4">Module</th>
                      <th className="py-2 pr-4">Decision Ref</th>
                      <th className="py-2 pr-4">Authorised</th>
                      <th className="py-2 pr-4">Outstanding</th>
                      <th className="py-2 pr-4">Eligibility</th>
                      <th className="py-2">Settlement</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(queueQuery.data ?? []).map((q) => (
                      <tr key={q.claim_id} className="border-b last:border-0">
                        <td className="py-2.5 pr-4 font-medium">{q.claim_reference}</td>
                        <td className="py-2.5 pr-4 capitalize">{q.insurance_type}</td>
                        <td className="py-2.5 pr-4 font-mono text-xs">
                          {q.decision_reference ?? "-"}
                        </td>
                        <td className="py-2.5 pr-4">
                          {formatMoney(q.authorised_amount_paise, q.currency)}
                        </td>
                        <td className="py-2.5 pr-4">
                          {formatMoney(q.outstanding_amount_paise, q.currency)}
                        </td>
                        <td className="py-2.5 pr-4">
                          <Badge
                            variant={
                              q.eligibility_status === "ELIGIBLE" ? "secondary" : "outline"
                            }
                          >
                            {q.eligibility_status}
                          </Badge>
                        </td>
                        <td className="py-2.5">
                          {q.settlement_reference ? (
                            <span className="font-mono text-xs">
                              {q.settlement_reference} ({q.settlement_status})
                            </span>
                          ) : (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                setBenClaimId(q.claim_id);
                                setBenInsType(q.insurance_type);
                              }}
                            >
                              Select for Beneficiary
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="settlements">
          <Card>
            <CardHeader>
              <CardTitle>Settlement Instructions & Maker-Checker</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {(settlementsQuery.data ?? []).length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">
                  No settlement instructions created yet.
                </p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Reference</th>
                      <th className="py-2 pr-4">Claim</th>
                      <th className="py-2 pr-4">Type</th>
                      <th className="py-2 pr-4">Net Payable</th>
                      <th className="py-2 pr-4">Paid</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(settlementsQuery.data ?? []).map((s) => (
                      <tr key={s.id} className="border-b last:border-0">
                        <td className="py-2.5 pr-4 font-medium">
                          <button
                            type="button"
                            className="text-blue-600 hover:underline"
                            onClick={() => setSelectedSettlementId(s.id)}
                          >
                            {s.settlement_reference}
                          </button>
                        </td>
                        <td className="py-2.5 pr-4">{s.claim_reference}</td>
                        <td className="py-2.5 pr-4">{s.settlement_type}</td>
                        <td className="py-2.5 pr-4">
                          {formatMoney(s.net_payable_paise, s.currency)}
                        </td>
                        <td className="py-2.5 pr-4">
                          {formatMoney(s.paid_amount_paise, s.currency)}
                        </td>
                        <td className="py-2.5 pr-4">
                          <Badge variant="secondary">{s.settlement_status}</Badge>
                        </td>
                        <td className="flex flex-wrap gap-1 py-2">
                          {s.settlement_status === "DRAFT" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                settlementActionMutation.mutate({ id: s.id, action: "submit" })
                              }
                            >
                              Submit
                            </Button>
                          )}
                          {s.settlement_status === "PENDING_APPROVAL" && (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() =>
                                  settlementActionMutation.mutate({
                                    id: s.id,
                                    action: "approve",
                                    reason: "Checker approved settlement",
                                  })
                                }
                              >
                                Approve
                              </Button>
                              <Button
                                size="sm"
                                variant="destructive"
                                onClick={() =>
                                  settlementActionMutation.mutate({
                                    id: s.id,
                                    action: "reject",
                                    reason: "Returned for correction",
                                  })
                                }
                              >
                                Reject
                              </Button>
                            </>
                          )}
                          {s.settlement_status === "APPROVED" && (
                            <Button
                              size="sm"
                              onClick={() => initiatePaymentMutation.mutate(s.id)}
                            >
                              Initiate Payout
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="beneficiaries" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Register & Mask Beneficiary Destination</CardTitle>
              <CardDescription>
                Account numbers are masked immediately; raw credentials are never stored in frontend or audit logs.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 md:grid-cols-3">
              <Input
                value={benClaimId}
                onChange={(e) => setBenClaimId(e.target.value)}
                placeholder="Claim UUID"
              />
              <Select value={benInsType} onValueChange={setBenInsType}>
                <SelectTrigger>
                  <SelectValue placeholder="Insurance Type" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="motor">Motor</SelectItem>
                  <SelectItem value="health">Health</SelectItem>
                  <SelectItem value="life">Life</SelectItem>
                </SelectContent>
              </Select>
              <Select value={benDestType} onValueChange={setBenDestType}>
                <SelectTrigger>
                  <SelectValue placeholder="Destination Type" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="policyholder">Policyholder</SelectItem>
                  <SelectItem value="repairer">Authorised Repairer</SelectItem>
                  <SelectItem value="hospital">Healthcare Provider</SelectItem>
                  <SelectItem value="nominee">Verified Nominee</SelectItem>
                </SelectContent>
              </Select>
              <Input
                value={benHolder}
                onChange={(e) => setBenHolder(e.target.value)}
                placeholder="Account Holder Name"
              />
              <Input
                value={benAccount}
                onChange={(e) => setBenAccount(e.target.value)}
                placeholder="Account Number"
              />
              <div className="flex gap-2">
                <Input
                  value={benIfsc}
                  onChange={(e) => setBenIfsc(e.target.value)}
                  placeholder="IFSC / Bank Code"
                />
                <Button
                  onClick={() => createBenMutation.mutate()}
                  disabled={createBenMutation.isPending}
                >
                  Save
                </Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Beneficiary Destinations</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Ref</th>
                    <th className="py-2 pr-4">Holder</th>
                    <th className="py-2 pr-4">Masked Account</th>
                    <th className="py-2 pr-4">IFSC</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {(beneficiariesQuery.data ?? []).map((b) => (
                    <tr key={b.id} className="border-b last:border-0">
                      <td className="py-2.5 pr-4 font-mono text-xs">{b.beneficiary_reference}</td>
                      <td className="py-2.5 pr-4 font-medium">{b.account_holder_name}</td>
                      <td className="py-2.5 pr-4 font-mono text-xs">{b.masked_account_number}</td>
                      <td className="py-2.5 pr-4 font-mono text-xs">{b.bank_code_or_ifsc}</td>
                      <td className="py-2.5 pr-4">
                        <Badge variant="secondary">{b.verification_status}</Badge>
                      </td>
                      <td className="flex gap-1 py-2">
                        {b.verification_status === "PENDING" && (
                          <>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                verifyBenMutation.mutate({ id: b.id, status: "VERIFIED" })
                              }
                            >
                              Verify
                            </Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              onClick={() =>
                                verifyBenMutation.mutate({ id: b.id, status: "REJECTED" })
                              }
                            >
                              Reject
                            </Button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="payments">
          <Card>
            <CardHeader>
              <CardTitle>Idempotent Payout Attempts</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-slate-500">
                    <th className="py-2 pr-4">Payment Ref</th>
                    <th className="py-2 pr-4">Provider Ref</th>
                    <th className="py-2 pr-4">UTR</th>
                    <th className="py-2 pr-4">Amount</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {(paymentsQuery.data ?? []).map((p) => (
                    <tr key={p.id} className="border-b last:border-0">
                      <td className="py-2.5 pr-4 font-mono text-xs">{p.payment_reference}</td>
                      <td className="py-2.5 pr-4 font-mono text-xs">
                        {p.provider_reference ?? "-"}
                      </td>
                      <td className="py-2.5 pr-4 font-mono text-xs">{p.utr_reference ?? "-"}</td>
                      <td className="py-2.5 pr-4">
                        {formatMoney(p.requested_amount_paise, p.currency)}
                      </td>
                      <td className="py-2.5">
                        <Badge
                          variant={
                            p.attempt_status === "SUCCESS"
                              ? "secondary"
                              : p.attempt_status === "FAILED"
                                ? "destructive"
                                : "outline"
                          }
                        >
                          {p.attempt_status}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="reconciliation" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Reconciliation Batches</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {(batchesQuery.data ?? []).length === 0 ? (
                <p className="py-6 text-center text-sm text-slate-500">
                  No reconciliation batches imported yet.
                </p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">Batch Ref</th>
                      <th className="py-2 pr-4">Source</th>
                      <th className="py-2 pr-4">Matched / Discrepancies</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(batchesQuery.data ?? []).map((b) => (
                      <tr key={b.id} className="border-b last:border-0">
                        <td className="py-2.5 pr-4 font-medium">
                          <button
                            type="button"
                            className="text-blue-600 hover:underline"
                            onClick={() => setSelectedBatchId(b.id)}
                          >
                            {b.batch_reference}
                          </button>
                        </td>
                        <td className="py-2.5 pr-4">
                          {b.source_type} ({b.source_period})
                        </td>
                        <td className="py-2.5 pr-4">
                          {b.total_matched} / {b.total_discrepancies}
                        </td>
                        <td className="py-2.5 pr-4">
                          <Badge variant="secondary">{b.reconciliation_status}</Badge>
                        </td>
                        <td className="py-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => runReconMutation.mutate(b.id)}
                          >
                            Run Match
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          {batchDetailQuery.data && (
            <Card>
              <CardHeader>
                <CardTitle>
                  Batch Items — {batchDetailQuery.data.batch.batch_reference}
                </CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs uppercase text-slate-500">
                      <th className="py-2 pr-4">External Ref</th>
                      <th className="py-2 pr-4">Amount</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2">Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {batchDetailQuery.data.items.map((it) => (
                      <tr key={it.id} className="border-b last:border-0">
                        <td className="py-2.5 pr-4 font-mono text-xs">{it.external_reference}</td>
                        <td className="py-2.5 pr-4">
                          {formatMoney(it.external_amount_paise, it.external_currency)}
                        </td>
                        <td className="py-2.5 pr-4">
                          <Badge variant="outline">{it.match_status}</Badge>
                        </td>
                        <td className="py-2.5 text-xs text-slate-500">
                          {it.discrepancy_reason ?? "Matched"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </TabsContent>
      </Tabs>

      {selectedSettlementId && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Settlement Detail"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div className="max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-xl bg-white p-6 shadow-xl dark:bg-slate-900">
            <div className="flex items-center justify-between border-b pb-3">
              <h3 className="text-lg font-semibold">
                Settlement Detail —{" "}
                {settlementDetailQuery.data?.settlement.settlement_reference ?? "Loading..."}
              </h3>
              <Button variant="ghost" size="sm" onClick={() => setSelectedSettlementId(null)}>
                Close
              </Button>
            </div>
            {settlementDetailQuery.data && (
              <div className="mt-4 space-y-4 text-sm">
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <span className="text-slate-500">Claim:</span>{" "}
                    <strong>{settlementDetailQuery.data.settlement.claim_reference}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Beneficiary:</span>{" "}
                    <strong>
                      {settlementDetailQuery.data.beneficiary.account_holder_name} (
                      {settlementDetailQuery.data.beneficiary.masked_account_number})
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Authorised:</span>{" "}
                    <strong>
                      {formatMoney(
                        settlementDetailQuery.data.settlement.authorised_amount_paise,
                        settlementDetailQuery.data.settlement.currency
                      )}
                    </strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Paid:</span>{" "}
                    <strong>
                      {formatMoney(
                        settlementDetailQuery.data.settlement.paid_amount_paise,
                        settlementDetailQuery.data.settlement.currency
                      )}
                    </strong>
                  </div>
                </div>
                <div className="space-y-2">
                  <h4 className="font-semibold">Financial Audit History</h4>
                  {settlementDetailQuery.data.audit_events.map((ev) => (
                    <div
                      key={ev.id}
                      className="flex items-center justify-between rounded border px-3 py-2 text-xs"
                    >
                      <div>
                        <Badge variant="outline" className="mr-2">
                          {ev.action}
                        </Badge>
                        <span>{ev.reason}</span>
                      </div>
                      <span className="text-slate-500">
                        {new Date(ev.occurred_at).toLocaleString()}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
