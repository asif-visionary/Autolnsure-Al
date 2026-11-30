import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import { ArrowLeft, CheckCircle2, Download, Receipt, RotateCcw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import { env } from "@/lib/env";
import { formatPaiseINR } from "@/lib/formatters";
import { getSupabaseClient } from "@/lib/supabase";
import type { PaymentDetail, RefundItem } from "@/types/payments";

const refundSchema = z.object({
  amount_inr: z
    .string()
    .trim()
    .regex(/^\d+(\.\d{1,2})?$/, "Enter a valid INR amount (e.g., 500.00)"),
  reason: z.string().trim().min(5, "Please provide a reason (at least 5 characters)").max(500),
});

type RefundFormValues = z.infer<typeof refundSchema>;

export function PaymentDetailPage() {
  const { paymentId } = useParams<{ paymentId: string }>();
  const queryClient = useQueryClient();
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [refundNotice, setRefundNotice] = useState<string | null>(null);

  const detailQuery = useQuery({
    queryKey: ["payment-detail", paymentId],
    enabled: Boolean(paymentId),
    queryFn: () => apiRequest<PaymentDetail>(`/customer/payments/${paymentId}`),
  });

  const refundsQuery = useQuery({
    queryKey: ["payment-refunds", paymentId],
    enabled: Boolean(paymentId),
    queryFn: () => apiRequest<RefundItem[]>(`/customer/payments/${paymentId}/refunds`),
  });

  const form = useForm<RefundFormValues>({
    resolver: zodResolver(refundSchema),
    defaultValues: { amount_inr: "", reason: "" },
  });

  const refundMutation = useMutation({
    mutationFn: (values: RefundFormValues) => {
      const [whole, frac = ""] = values.amount_inr.split(".");
      const paise = Number(whole) * 100 + Number((frac + "00").slice(0, 2));
      return apiRequest<RefundItem>(`/customer/payments/${paymentId}/refund-requests`, {
        method: "POST",
        headers: { "Idempotency-Key": `ref-${paymentId}-${Date.now()}` },
        body: JSON.stringify({ requested_amount_paise: paise, reason: values.reason }),
      });
    },
    onSuccess: (res) => {
      setRefundNotice(`Refund request submitted (${res.refund_status}).`);
      form.reset();
      void queryClient.invalidateQueries({ queryKey: ["payment-detail", paymentId] });
      void queryClient.invalidateQueries({ queryKey: ["payment-refunds", paymentId] });
    },
    onError: (err: Error) => {
      setRefundNotice(err.message || "Unable to submit refund request.");
    },
  });

  const handleDownloadReceipt = async () => {
    if (!paymentId) return;
    setDownloadError(null);
    try {
      const { data } = await getSupabaseClient().auth.getSession();
      const token = data.session?.access_token;
      const resp = await fetch(`${env.apiBaseUrl}/customer/payments/${paymentId}/receipt/download`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) {
        throw new Error("Could not download receipt PDF.");
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${detailQuery.data?.receipt_number || "payment-receipt"}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDownloadError(err instanceof Error ? err.message : "Download failed.");
    }
  };

  const detail = detailQuery.data;

  return (
    <AppShell title="Payment Details">
      <div className="space-y-6">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" asChild>
            <Link to="/payments">
              <ArrowLeft className="mr-1 h-4 w-4" /> Back to Payments
            </Link>
          </Button>
        </div>

        {detailQuery.isLoading ? (
          <p className="text-sm text-muted-foreground">Loading payment record...</p>
        ) : detailQuery.isError || !detail ? (
          <Alert variant="destructive">
            <AlertDescription>Payment record not found.</AlertDescription>
          </Alert>
        ) : (
          <>
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-lg">
                      <Receipt className="h-5 w-5 text-primary" />
                      Transaction {detail.gateway_payment_id}
                    </CardTitle>
                    <CardDescription>
                      {detail.purpose} · Policy {detail.policy_number_masked || "****"}
                    </CardDescription>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge>{detail.payment_status.replace("_", " ")}</Badge>
                    {detail.receipt_available && (
                      <Button size="sm" onClick={() => void handleDownloadReceipt()}>
                        <Download className="mr-1.5 h-4 w-4" />
                        Download Receipt
                      </Button>
                    )}
                  </div>
                </div>
              </CardHeader>
              <CardContent className="grid gap-4 md:grid-cols-4">
                <div>
                  <div className="text-xs text-muted-foreground">Amount Paid</div>
                  <div className="text-lg font-semibold">{formatPaiseINR(detail.amount_paise)}</div>
                </div>
                <div>
                  <div className="text-xs text-muted-foreground">Method</div>
                  <div className="font-medium uppercase">{detail.payment_method_category}</div>
                </div>
                <div>
                  <div className="text-xs text-muted-foreground">Settlement Status</div>
                  <div className="font-medium capitalize">{detail.merchant_settlement_status}</div>
                </div>
                <div>
                  <div className="text-xs text-muted-foreground">Refunded</div>
                  <div className="font-medium">{formatPaiseINR(detail.refunded_amount_paise)}</div>
                </div>
              </CardContent>
              {downloadError && (
                <CardContent className="pt-0">
                  <Alert variant="destructive">
                    <AlertDescription>{downloadError}</AlertDescription>
                  </Alert>
                </CardContent>
              )}
            </Card>

            <div className="grid gap-6 md:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Payment Lifecycle &amp; Audit Events</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  {detail.audit_events.map((ev) => (
                    <div key={ev.id} className="flex items-start gap-2.5 text-sm">
                      <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-600" />
                      <div>
                        <div className="font-medium">{ev.event_type.replace(/_/g, " ")}</div>
                        <div className="text-xs text-muted-foreground">
                          {ev.actor_type} · {new Date(ev.created_at).toLocaleString()}
                        </div>
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <RotateCcw className="h-4 w-4" /> Refund Requests
                  </CardTitle>
                  <CardDescription>
                    Refundable balance: {formatPaiseINR(detail.refundable_balance_paise)}. Requests require staff authorization.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {refundNotice && (
                    <Alert>
                      <AlertDescription>{refundNotice}</AlertDescription>
                    </Alert>
                  )}
                  {detail.refundable_balance_paise > 0 && (
                    <form
                      onSubmit={form.handleSubmit((vals) => refundMutation.mutate(vals))}
                      className="space-y-3"
                    >
                      <div className="space-y-1">
                        <Label htmlFor="refund-amount">Amount (INR)</Label>
                        <Input id="refund-amount" placeholder="500.00" {...form.register("amount_inr")} />
                        {form.formState.errors.amount_inr && (
                          <p className="text-xs text-destructive">{form.formState.errors.amount_inr.message}</p>
                        )}
                      </div>
                      <div className="space-y-1">
                        <Label htmlFor="refund-reason">Reason</Label>
                        <Input
                          id="refund-reason"
                          placeholder="Duplicate charge or policy cancellation"
                          {...form.register("reason")}
                        />
                        {form.formState.errors.reason && (
                          <p className="text-xs text-destructive">{form.formState.errors.reason.message}</p>
                        )}
                      </div>
                      <Button type="submit" size="sm" disabled={refundMutation.isPending}>
                        Submit Refund Request
                      </Button>
                    </form>
                  )}
                  <div className="space-y-2">
                    {(refundsQuery.data || []).map((rf) => (
                      <div key={rf.id} className="rounded-md border p-3 text-sm">
                        <div className="flex items-center justify-between">
                          <span className="font-medium">{formatPaiseINR(rf.requested_amount_paise)}</span>
                          <Badge variant="outline">{rf.refund_status}</Badge>
                        </div>
                        <p className="mt-1 text-xs text-muted-foreground">{rf.reason}</p>
                        {rf.gateway_refund_id && (
                          <p className="mt-1 font-mono text-xs text-muted-foreground">
                            Ref: {rf.gateway_refund_id}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
