import { describe, expect, it, vi, beforeEach } from "vitest";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { PaymentsPage } from "@/pages/PaymentsPage";
import { PaymentDetailPage } from "@/pages/PaymentDetailPage";

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({
    session: { access_token: "test-token" },
    user: { id: "cust-1", email: "test@example.com" },
    authContext: {
      user_id: "cust-1",
      email: "test@example.com",
      email_verified: true,
      phone_e164: "+919876543210",
      phone_verified: true,
      role: "customer",
      onboarding_status: "completed",
      onboarding_step: 4,
      mfa_enrolled: false,
      aal: "aal1",
      account_status: "active",
    },
    isLoading: false,
    isOffline: false,
    aalRequired: false,
    signOut: vi.fn(),
    refreshAuthContext: vi.fn(),
  }),
}));

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({
    auth: {
      getSession: async () => ({ data: { session: { access_token: "test-token" } } }),
    },
  }),
}));

function wrap(ui: React.ReactNode, initialEntries: string[] = ["/payments"]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Phase 6 Payments & Razorpay Checkout UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders PaymentsPage with gateway unavailable banner", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/customer/payments/capabilities")) {
          return new Response(
            JSON.stringify({
              gateway: "razorpay",
              mode: "unavailable",
              available: false,
              checkout_key_id: null,
              upi_intent_supported: false,
              dynamic_qr_supported: false,
              cards_supported: false,
              netbanking_supported: false,
              capture_mode: "automatic",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/customer/payments/obligations")) {
          return new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 10 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    render(wrap(<PaymentsPage />));

    await waitFor(() => {
      expect(screen.getByText("Payment Gateway Currently Unavailable")).toBeInTheDocument();
      expect(screen.getByText("Gateway Unavailable")).toBeInTheDocument();
    });
  });

  it("renders PaymentsPage with obligation list, pay button, and disabled paid button", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/customer/payments/capabilities")) {
          return new Response(
            JSON.stringify({
              gateway: "razorpay",
              mode: "razorpay_test",
              available: true,
              checkout_key_id: "rzp_test_123",
              upi_intent_supported: true,
              dynamic_qr_supported: true,
              cards_supported: true,
              netbanking_supported: true,
              capture_mode: "automatic",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/customer/payments/obligations")) {
          return new Response(
            JSON.stringify([
              {
                id: "ob-1",
                policy_id: "pol-1",
                renewal_request_id: null,
                quote_id: null,
                obligation_type: "policy_premium",
                policy_number_masked: "**********1234",
                insurer_name: "HDFC ERGO",
                vehicle_registration_masked: "KA01**1234",
                vehicle_make_model: "Hyundai Creta",
                policy_type: "comprehensive",
                base_premium_paise: 1525424,
                tax_paise: 274576,
                discount_paise: 0,
                amount_paise: 1800000,
                currency: "INR",
                status: "unpaid",
                eligibility_state: "payment_available",
                eligibility_reason: null,
                source_reference: "HDFC-REF-1",
                due_at: null,
                paid_at: null,
                created_at: new Date().toISOString(),
              },
              {
                id: "ob-2",
                policy_id: "pol-2",
                renewal_request_id: null,
                quote_id: null,
                obligation_type: "renewal_premium",
                policy_number_masked: "**********5678",
                insurer_name: "ICICI Lombard",
                vehicle_registration_masked: "TN09**5678",
                vehicle_make_model: "Kia Seltos",
                policy_type: "comprehensive",
                base_premium_paise: 1000000,
                tax_paise: 180000,
                discount_paise: 0,
                amount_paise: 1180000,
                currency: "INR",
                status: "paid",
                eligibility_state: "payment_already_completed",
                eligibility_reason: "Payment completed.",
                source_reference: "ICICI-REF-2",
                due_at: null,
                paid_at: new Date().toISOString(),
                created_at: new Date().toISOString(),
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 10 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    render(wrap(<PaymentsPage />));

    await waitFor(() => {
      expect(screen.getByText(/HDFC ERGO/)).toBeInTheDocument();
      expect(screen.getByText(/\*\*\*\*\*\*\*\*\*\*1234/)).toBeInTheDocument();
      expect(screen.getByText(/ICICI Lombard/)).toBeInTheDocument();
    });

    const payNowBtn = screen.getByRole("button", { name: /Pay Now/i });
    const paidBtn = screen.getByRole("button", { name: /^Paid$/i });
    expect(payNowBtn).not.toBeDisabled();
    expect(paidBtn).toBeDisabled();
  });

  it("renders PaymentsPage transaction history with search and status filter", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/customer/payments/capabilities")) {
          return new Response(
            JSON.stringify({
              gateway: "razorpay",
              mode: "razorpay_test",
              available: true,
              checkout_key_id: "rzp_test_123",
              upi_intent_supported: true,
              dynamic_qr_supported: true,
              cards_supported: true,
              netbanking_supported: true,
              capture_mode: "automatic",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/customer/payments/obligations")) {
          return new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "pay-1",
                gateway_payment_id: "pay_TestMasked999",
                amount_paise: 1800000,
                refunded_amount_paise: 0,
                currency: "INR",
                payment_status: "payment_captured",
                payment_method_category: "upi",
                merchant_settlement_status: "settled",
                policy_id: "pol-1",
                policy_number_masked: "**********1234",
                purpose: "Policy Premium",
                receipt_available: true,
                captured_at: new Date().toISOString(),
                created_at: new Date().toISOString(),
              },
            ],
            total: 1,
            page: 1,
            page_size: 10,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    render(wrap(<PaymentsPage />));

    await waitFor(() => {
      expect(screen.getByText("pay_TestMasked999")).toBeInTheDocument();
      expect(screen.getByText("UPI")).toBeInTheDocument();
      expect(screen.getByLabelText("Search payments")).toBeInTheDocument();
      expect(screen.getByLabelText("Filter payment status")).toBeInTheDocument();
    });
  });

  it("renders PaymentDetailPage with audit timeline, receipt button, and refund validation", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/refunds")) {
          return new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response(
          JSON.stringify({
            id: "pay-1",
            payment_order_id: "ord-1",
            premium_obligation_id: "ob-1",
            gateway_payment_id: "pay_Detail001",
            amount_paise: 1800000,
            refunded_amount_paise: 0,
            refundable_balance_paise: 1800000,
            currency: "INR",
            payment_status: "payment_captured",
            payment_method_category: "upi",
            merchant_settlement_status: "settled",
            policy_id: "pol-1",
            policy_number_masked: "**********1234",
            purpose: "Policy Premium",
            receipt_available: true,
            receipt_number: "RCPT-2026-0001",
            captured_at: new Date().toISOString(),
            created_at: new Date().toISOString(),
            attempts: [],
            audit_events: [
              {
                id: "ev-1",
                event_type: "payment_captured",
                actor_type: "gateway_verify",
                details_json: {},
                created_at: new Date().toISOString(),
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    render(
      wrap(
        <Routes>
          <Route path="/payments/:paymentId" element={<PaymentDetailPage />} />
        </Routes>,
        ["/payments/pay-1"],
      ),
    );

    await waitFor(() => {
      expect(screen.getByText(/Transaction pay_Detail001/)).toBeInTheDocument();
      expect(screen.getAllByText(/payment captured/i).length).toBeGreaterThanOrEqual(2);
      expect(screen.getByRole("button", { name: /Download Receipt/i })).toBeInTheDocument();
    });

    // Trigger invalid refund amount validation
    const amountInput = screen.getByLabelText("Amount (INR)");
    fireEvent.change(amountInput, { target: { value: "abc" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit Refund Request/i }));

    await waitFor(() => {
      expect(screen.getByText(/Enter a valid INR amount/i)).toBeInTheDocument();
    });
  });

  it("runs Pay Now -> Razorpay Checkout -> verify -> Payment Successful and handles dismiss retry", async () => {
    let dismissCallback: (() => void) | undefined;
    let successCallback:
      | ((resp: {
          razorpay_order_id: string;
          razorpay_payment_id: string;
          razorpay_signature: string;
        }) => void)
      | undefined;

    class MockRazorpay {
      constructor(opts: {
        handler: typeof successCallback;
        modal?: { ondismiss?: () => void };
      }) {
        successCallback = opts.handler;
        dismissCallback = opts.modal?.ondismiss;
      }
      on() {
        // noop
      }
      open() {
        // noop
      }
    }
    (window as unknown as { Razorpay?: typeof MockRazorpay }).Razorpay = MockRazorpay;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/customer/payments/capabilities")) {
          return new Response(
            JSON.stringify({
              gateway: "razorpay",
              mode: "razorpay_test",
              available: true,
              checkout_key_id: "rzp_test_MockKey",
              upi_intent_supported: true,
              dynamic_qr_supported: true,
              cards_supported: true,
              netbanking_supported: true,
              capture_mode: "automatic",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/customer/payments/obligations")) {
          return new Response(
            JSON.stringify([
              {
                id: "ob-pay-1",
                policy_id: "pol-1",
                renewal_request_id: null,
                quote_id: null,
                obligation_type: "policy_premium",
                policy_number_masked: "******0001",
                insurer_name: "AutoInsure Demo",
                vehicle_registration_masked: "KA01**1234",
                vehicle_make_model: "Maruti Swift",
                policy_type: "comprehensive",
                base_premium_paise: 1000000,
                tax_paise: 180000,
                discount_paise: 0,
                amount_paise: 1180000,
                currency: "INR",
                status: "unpaid",
                eligibility_state: "payment_available",
                eligibility_reason: null,
                source_reference: "POL-DEMO-2026-0001",
                due_at: null,
                paid_at: null,
                created_at: new Date().toISOString(),
              },
            ]),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/customer/payments/create-order")) {
          return new Response(
            JSON.stringify({
              id: "ord-local-1",
              premium_obligation_id: "ob-pay-1",
              gateway: "razorpay",
              gateway_order_id: "order_Test123",
              receipt_ref: "rcpt_test123",
              amount_paise: 1180000,
              currency: "INR",
              order_status: "order_created",
              checkout_key_id: "rzp_test_MockKey",
              merchant_name: "AutoInsure AI",
              upi_intent_supported: true,
              dynamic_qr_supported: true,
              cards_supported: true,
              netbanking_supported: true,
              expires_at: new Date(Date.now() + 900_000).toISOString(),
              created_at: new Date().toISOString(),
            }),
            { status: 201, headers: { "Content-Type": "application/json" } },
          );
        }
        if (url.includes("/customer/payments/verify")) {
          return new Response(
            JSON.stringify({
              payment_id: "pay-local-1",
              payment_order_id: "ord-local-1",
              order_status: "payment_captured",
              obligation_status: "paid",
              receipt_available: true,
              message: "Payment verified and confirmed.",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          );
        }
        return new Response(
          JSON.stringify({ items: [], total: 0, page: 1, page_size: 10 }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    render(wrap(<PaymentsPage />));

    const payBtn = await screen.findByRole("button", { name: /Pay Now/i });
    expect(payBtn).toBeEnabled();

    fireEvent.click(payBtn);

    await waitFor(() => {
      expect(screen.getByText(/Checkout opened/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Checkout Open/i })).toBeDisabled();
    });

    // Dismissing checkout transitions to retryable failed state
    await act(async () => {
      dismissCallback?.();
    });
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Payment Failed — Retry/i })).toBeEnabled();
    });

    // Retry and complete payment
    fireEvent.click(screen.getByRole("button", { name: /Payment Failed — Retry/i }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Checkout Open/i })).toBeDisabled();
    });

    await act(async () => {
      successCallback?.({
        razorpay_order_id: "order_Test123",
        razorpay_payment_id: "pay_Test123",
        razorpay_signature: "sig_test_1234567890abcdef",
      });
    });

    await waitFor(() => {
      expect(screen.getAllByText(/Payment verified and confirmed/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/Ref: pay_Test123/i)).toBeInTheDocument();
    });

    delete (window as unknown as { Razorpay?: unknown }).Razorpay;
  });
});
