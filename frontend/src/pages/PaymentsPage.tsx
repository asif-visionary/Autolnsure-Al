import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  CreditCard,
  Download,
  ExternalLink,
  RefreshCw,
  Search,
  ShieldCheck,
  Smartphone,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import { loadRazorpayCheckoutScript } from "@/lib/razorpay";
import type {
  GatewayCapabilities,
  PaymentListResponse,
  PaymentOrder,
  PaymentVerifyResponse,
  PremiumObligation,
} from "@/types/payments";

type PaymentFlowState =
  | "INITIAL"
  | "QUOTE_LOADING"
  | "QUOTE_VALID"
  | "VALIDATION_ERROR"
  | "CREATING_ORDER"
  | "CHECKOUT_READY"
  | "PAYMENT_PROCESSING"
  | "PAYMENT_SUCCESS"
  | "PAYMENT_FAILED";

const STATUS_BADGE: Record<string, { label: string; className: string }> = {
  payment_captured: { label: "Paid", className: "bg-emerald-600 text-white" },
  payment_authorized: { label: "Pending Capture", className: "bg-amber-600 text-white" },
  payment_failed: { label: "Failed", className: "bg-destructive text-destructive-foreground" },
  partially_refunded: { label: "Partially Refunded", className: "bg-sky-600 text-white" },
  refunded: { label: "Refunded", className: "bg-slate-600 text-white" },
};

export function PaymentsPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [flowStateByObligation, setFlowStateByObligation] = useState<
    Record<string, PaymentFlowState>
  >({});
  const [checkoutBanner, setCheckoutBanner] = useState<{
    tone: "info" | "success" | "warning" | "error";
    title: string;
    message: string;
  } | null>(null);

  const capabilitiesQuery = useQuery({
    queryKey: ["payment-capabilities"],
    queryFn: () => apiRequest<GatewayCapabilities>("/customer/payments/capabilities"),
  });

  const obligationsQuery = useQuery({
    queryKey: ["premium-obligations"],
    queryFn: () => apiRequest<PremiumObligation[]>("/customer/payments/obligations"),
  });

  const historyQuery = useQuery({
    queryKey: ["payment-history", statusFilter, search, page],
    queryFn: () => {
      const params = new URLSearchParams({ page: String(page), page_size: "10" });
      if (statusFilter) params.set("status", statusFilter);
      if (search.trim()) params.set("search", search.trim());
      return apiRequest<PaymentListResponse>(`/customer/payments?${params.toString()}`);
    },
  });

  const setObligationFlowState = (obligationId: string, state: PaymentFlowState) => {
    setFlowStateByObligation((prev) => ({ ...prev, [obligationId]: state }));
  };

  const verifyMutation = useMutation({
    mutationFn: (payload: {
      obligationId: string;
      payment_order_id: string;
      razorpay_order_id: string;
      razorpay_payment_id: string;
      razorpay_signature: string;
    }) => {
      const { obligationId: _obligationId, ...verifyBody } = payload;
      return apiRequest<PaymentVerifyResponse>("/customer/payments/verify", {
        method: "POST",
        body: JSON.stringify(verifyBody),
      });
    },
    onSuccess: (res, vars) => {
      const captured = res.order_status === "payment_captured";
      setObligationFlowState(
        vars.obligationId,
        captured ? "PAYMENT_SUCCESS" : "PAYMENT_FAILED"
      );
      setCheckoutBanner({
        tone: captured ? "success" : "warning",
        title: captured ? "Payment verified and confirmed" : "Payment pending confirmation",
        message: `${res.message} (Ref: ${vars.razorpay_payment_id})`,
      });
      void queryClient.invalidateQueries({ queryKey: ["premium-obligations"] });
      void queryClient.invalidateQueries({ queryKey: ["payment-history"] });
    },
    onError: (err: Error, vars) => {
      setObligationFlowState(vars.obligationId, "PAYMENT_FAILED");
      setCheckoutBanner({
        tone: "error",
        title: "Payment verification failed",
        message: err.message || "Could not verify payment with server.",
      });
    },
  });

  const createOrderMutation = useMutation({
    onMutate: (obligation: PremiumObligation) => {
      setObligationFlowState(obligation.id, "CREATING_ORDER");
    },
    mutationFn: async (obligation: PremiumObligation) => {
      const idemKey = `pay-${obligation.id}-${Date.now()}`;
      return apiRequest<PaymentOrder>("/customer/payments/create-order", {
        method: "POST",
        headers: { "Idempotency-Key": idemKey },
        body: JSON.stringify({ premium_obligation_id: obligation.id }),
      });
    },
    onSuccess: async (order, obligation) => {
      if (!order.checkout_key_id) {
        setObligationFlowState(obligation.id, "PAYMENT_FAILED");
        setCheckoutBanner({
          tone: "warning",
          title: "Gateway checkout unavailable",
          message: "Payment gateway key is not configured in this environment.",
        });
        return;
      }
      const loaded = await loadRazorpayCheckoutScript();
      if (!loaded || !window.Razorpay) {
        setObligationFlowState(obligation.id, "PAYMENT_FAILED");
        setCheckoutBanner({
          tone: "error",
          title: "Checkout SDK failed to load",
          message: "Unable to load Razorpay Standard Checkout. Check your network and retry.",
        });
        return;
      }
      let settledInCheckout = false;
      setObligationFlowState(obligation.id, "CHECKOUT_READY");
      setCheckoutBanner({
        tone: "info",
        title: "Checkout opened",
        message: `Complete payment in Razorpay Checkout (${order.gateway_order_id}). Do not refresh until verification finishes.`,
      });
      const rzp = new window.Razorpay({
        key: order.checkout_key_id,
        amount: order.amount_paise,
        currency: order.currency,
        name: order.merchant_name,
        description: `Premium Payment (${order.receipt_ref})`,
        order_id: order.gateway_order_id,
        handler: (response) => {
          settledInCheckout = true;
          setObligationFlowState(obligation.id, "PAYMENT_PROCESSING");
          setCheckoutBanner({
            tone: "info",
            title: "Verifying payment with server...",
            message: "Checking authoritative payment capture status. Please wait.",
          });
          verifyMutation.mutate({
            obligationId: obligation.id,
            payment_order_id: order.id,
            razorpay_order_id: response.razorpay_order_id,
            razorpay_payment_id: response.razorpay_payment_id,
            razorpay_signature: response.razorpay_signature,
          });
        },
        modal: {
          ondismiss: () => {
            if (settledInCheckout) return;
            setObligationFlowState(obligation.id, "PAYMENT_FAILED");
            setCheckoutBanner({
              tone: "warning",
              title: "Checkout dismissed",
              message:
                "You closed checkout before confirmation. If you already authorized payment, refresh status before retrying.",
            });
          },
        },
      });
      rzp.on("payment.failed", (resp) => {
        settledInCheckout = true;
        setObligationFlowState(obligation.id, "PAYMENT_FAILED");
        setCheckoutBanner({
          tone: "error",
          title: "Payment failed",
          message: resp.error?.description || "Gateway reported a failed payment attempt.",
        });
      });
      rzp.open();
    },
    onError: (err: Error, obligation) => {
      setObligationFlowState(obligation.id, "PAYMENT_FAILED");
      setCheckoutBanner({
        tone: "error",
        title: "Could not start payment order",
        message: err.message || "Unable to create payment order.",
      });
    },
  });

  const cap = capabilitiesQuery.data;

  return (
    <AppShell title="Payments & Premiums">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Payments &amp; Premiums</h1>
            <p className="text-sm text-muted-foreground">
              Pay verified policy &amp; renewal obligations via Razorpay Standard Checkout (UPI, Cards, NetBanking).
            </p>
          </div>
          {cap && (
            <Badge variant={cap.available ? "default" : "secondary"}>
              {cap.available
                ? `${cap.mode === "razorpay_test" ? "Razorpay Test Mode" : "Razorpay Live"} Ready`
                : "Gateway Unavailable"}
            </Badge>
          )}
        </div>

        {cap && !cap.available && (
          <Alert>
            <AlertTriangle className="h-4 w-4" />
            <AlertTitle>Payment Gateway Currently Unavailable</AlertTitle>
            <AlertDescription>
              Razorpay credentials are not active in this environment. Existing transaction history and receipts remain accessible below.
            </AlertDescription>
          </Alert>
        )}

        {checkoutBanner && (
          <Alert variant={checkoutBanner.tone === "error" ? "destructive" : "default"}>
            {checkoutBanner.tone === "success" ? (
              <CheckCircle2 className="h-4 w-4" />
            ) : (
              <Clock className="h-4 w-4" />
            )}
            <AlertTitle>{checkoutBanner.title}</AlertTitle>
            <AlertDescription>{checkoutBanner.message}</AlertDescription>
          </Alert>
        )}

        {/* Outstanding & Policy Premium Obligations */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <ShieldCheck className="h-5 w-5 text-primary" />
              Policy &amp; Renewal Premium Obligations
            </CardTitle>
            <CardDescription>
              All amounts are retrieved directly from verified policy or authorized renewal quote records.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {obligationsQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading verified premium obligations...</p>
            ) : obligationsQuery.isError ? (
              <p className="text-sm text-destructive">Failed to load premium obligations.</p>
            ) : !obligationsQuery.data?.length ? (
              <p className="text-sm text-muted-foreground">
                No verified policies with payable premium obligations found.
              </p>
            ) : (
              <div className="space-y-3">
                {obligationsQuery.data.map((ob) => {
                  const canPay = ob.eligibility_state === "payment_available";
                  const flowState = flowStateByObligation[ob.id];
                  const isBusy =
                    flowState === "CREATING_ORDER" ||
                    flowState === "CHECKOUT_READY" ||
                    flowState === "PAYMENT_PROCESSING";
                  const isCompleted =
                    ob.status === "paid" || flowState === "PAYMENT_SUCCESS";
                  const isPending =
                    ob.status === "payment_pending" &&
                    !isBusy &&
                    flowState !== "PAYMENT_FAILED" &&
                    flowState !== "PAYMENT_SUCCESS";
                  const buttonLabel =
                    ob.status === "paid"
                      ? "Paid"
                      : flowState === "PAYMENT_SUCCESS"
                        ? "Payment Successful"
                        : isPending
                          ? "Pending"
                          : flowState === "CREATING_ORDER"
                            ? "Creating Payment..."
                            : flowState === "CHECKOUT_READY"
                              ? "Checkout Open..."
                              : flowState === "PAYMENT_PROCESSING"
                                ? "Processing Payment..."
                                : flowState === "PAYMENT_FAILED"
                                  ? "Payment Failed — Retry"
                                  : "Pay Now";
                  return (
                    <div
                      key={ob.id}
                      className="flex flex-col justify-between gap-4 rounded-lg border p-4 md:flex-row md:items-center"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium">
                            {ob.insurer_name || "AutoInsure Policy"} · {ob.policy_number_masked || "****"}
                          </span>
                          <Badge variant="outline">{ob.obligation_type.replace("_", " ")}</Badge>
                          <Badge variant={ob.status === "paid" ? "default" : "secondary"}>
                            {ob.status.replace("_", " ")}
                          </Badge>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {ob.vehicle_make_model || "Vehicle"} ({ob.vehicle_registration_masked || "****"}) ·{" "}
                          Base: {formatPaiseINR(ob.base_premium_paise)} · Tax: {formatPaiseINR(ob.tax_paise)}
                        </p>
                        {ob.eligibility_reason && (
                          <p className="text-xs text-amber-700 dark:text-amber-400">{ob.eligibility_reason}</p>
                        )}
                      </div>
                      <div className="flex items-center gap-4">
                        <div className="text-right">
                          <div className="text-lg font-semibold">{formatPaiseINR(ob.amount_paise)}</div>
                          <div className="text-xs text-muted-foreground">{ob.currency}</div>
                        </div>
                        <Button
                          disabled={
                            !canPay ||
                            isCompleted ||
                            isPending ||
                            isBusy ||
                            createOrderMutation.isPending ||
                            verifyMutation.isPending
                          }
                          onClick={() => createOrderMutation.mutate(ob)}
                        >
                          <CreditCard className="mr-2 h-4 w-4" />
                          {buttonLabel}
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {cap?.available && (
              <div className="mt-4 flex flex-wrap items-center gap-3 rounded-md bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
                <Smartphone className="h-4 w-4" />
                <span>Supported via Razorpay Checkout:</span>
                {cap.upi_intent_supported && <Badge variant="outline">UPI Intent (GPay/PhonePe)</Badge>}
                {cap.dynamic_qr_supported && <Badge variant="outline">Dynamic UPI QR</Badge>}
                {cap.cards_supported && <Badge variant="outline">Credit / Debit Cards</Badge>}
                {cap.netbanking_supported && <Badge variant="outline">NetBanking</Badge>}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Transaction History */}
        <Card>
          <CardHeader>
            <div className="flex flex-col justify-between gap-3 md:flex-row md:items-center">
              <div>
                <CardTitle className="text-lg">Transaction History</CardTitle>
                <CardDescription>Verified payments, settlement status, and downloadable receipts.</CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    aria-label="Search payments"
                    placeholder="Search payment ref..."
                    className="w-48 pl-8"
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                  />
                </div>
                <select
                  aria-label="Filter payment status"
                  className="h-9 rounded-md border bg-background px-2 text-sm"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setPage(1);
                  }}
                >
                  <option value="">All Statuses</option>
                  <option value="payment_captured">Paid</option>
                  <option value="payment_authorized">Pending Capture</option>
                  <option value="partially_refunded">Partially Refunded</option>
                  <option value="refunded">Refunded</option>
                  <option value="payment_failed">Failed</option>
                </select>
                <Button variant="outline" size="icon" onClick={() => void historyQuery.refetch()} aria-label="Refresh history">
                  <RefreshCw className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {historyQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading transactions...</p>
            ) : !historyQuery.data?.items.length ? (
              <p className="text-sm text-muted-foreground">No transactions recorded yet.</p>
            ) : (
              <div className="space-y-3">
                {historyQuery.data.items.map((p) => {
                  const badge = STATUS_BADGE[p.payment_status] || {
                    label: p.payment_status,
                    className: "bg-secondary text-secondary-foreground",
                  };
                  return (
                    <div
                      key={p.id}
                      className="flex flex-col justify-between gap-3 rounded-lg border p-4 md:flex-row md:items-center"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm font-medium">{p.gateway_payment_id}</span>
                          <Badge className={badge.className}>{badge.label}</Badge>
                          <Badge variant="outline">{p.payment_method_category.toUpperCase()}</Badge>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {p.purpose} · Policy {p.policy_number_masked || "****"} ·{" "}
                          {new Date(p.created_at).toLocaleString()}
                        </p>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="font-semibold">{formatPaiseINR(p.amount_paise)}</span>
                        <Button variant="outline" size="sm" asChild>
                          <Link to={`/payments/${p.id}`}>
                            Details <ExternalLink className="ml-1 h-3.5 w-3.5" />
                          </Link>
                        </Button>
                        {p.receipt_available && (
                          <Button variant="secondary" size="sm" asChild>
                            <Link to={`/payments/${p.id}`}>
                              <Download className="mr-1 h-3.5 w-3.5" /> Receipt
                            </Link>
                          </Button>
                        )}
                      </div>
                    </div>
                  );
                })}
                {historyQuery.data.total > 10 && (
                  <div className="flex items-center justify-end gap-2 pt-2">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={page <= 1}
                      onClick={() => setPage((prev) => Math.max(1, prev - 1))}
                    >
                      Previous
                    </Button>
                    <span className="text-xs text-muted-foreground">Page {page}</span>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={page * 10 >= historyQuery.data.total}
                      onClick={() => setPage((prev) => prev + 1)}
                    >
                      Next
                    </Button>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
