# Phase 6 Payment Architecture — AutoInsure AI

## 1. Module Structure (`backend/app/modules/payments/`)
- `models.py` — 8 SQLAlchemy ORM models (`PremiumObligation`, `PaymentOrder`, `PaymentAttempt`, `Payment`, `PaymentWebhookEvent`, `Refund`, `PaymentReceipt`, `PaymentAuditEvent`) using `BigInteger` paise and UTC timestamps.
- `state_machine.py` — Guarded transition tables (`ORDER_TRANSITIONS`, `PAYMENT_TRANSITIONS`, `OBLIGATION_TRANSITIONS`, `REFUND_TRANSITIONS`) and exact `Decimal` INR-to-paise helpers (`inr_to_paise_exact`, `paise_to_inr_str`).
- `provider.py` — `PaymentGatewayProvider` protocol, `UnavailablePaymentProvider` (safe default), and `RazorpayPaymentProvider` (REST + HMAC-SHA256 verification).
- `receipts.py` — `build_payment_receipt_pdf()` generating PDF payment receipts (explicitly distinct from insurer GST tax invoices).
- `repository.py` — Customer-scoped async database access + `add_notification_safe` deduplication.
- `schemas.py` — Pydantic v2 contracts (`extra="forbid"` on all request payloads).
- `service.py` — Business logic: server-side obligation derivation, idempotent order creation, active-order reuse, signature verification, webhook processing, reconciliation, refunds, receipts, and renewal `issuance_pending` transitions.
- `router.py` — Customer routes (`/api/v1/customer/payments/*`, `/api/v1/customer/renewal-requests/*`), webhook route (`/api/v1/webhooks/razorpay`), and token-protected internal routes (`/api/v1/internal/*`).

## 2. Trust Boundaries
1. **Frontend (`PaymentsPage.tsx`, `PaymentDetailPage.tsx`)**: Never supplies `amount_paise`; receives only `checkout_key_id` and `gateway_order_id`. Checkout callback only triggers server-side `/verify`.
2. **Backend API**: Sole authority for `amount_paise`, policy/quote eligibility, signature verification, and state persistence.
3. **Gateway (`RazorpayPaymentProvider`)**: `key_secret` and `webhook_secret` remain strictly on the backend.
4. **PostgreSQL RLS**: 7 customer tables enforce `customer_id = auth.uid()` `SELECT` policies; `payment_webhook_events` has `REVOKE ALL` from `PUBLIC`, `anon`, and `authenticated`.
