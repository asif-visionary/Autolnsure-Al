# Phase 6 Payment Reconciliation (`POST /api/v1/internal/payments/reconcile`)

## 1. Trigger & Authorization
- Invoked by scheduled internal worker / cron with `X-Internal-Service-Token` verified via constant-time `hmac.compare_digest`. Missing/invalid tokens return `403 FORBIDDEN_INTERNAL_ENDPOINT`.

## 2. Eligibility & Batch Bounds
- Queries unresolved `PaymentOrder` records in active states (`order_created`, `checkout_initiated`, `payment_pending`, `verification_pending`, `payment_authorized`) capped at **100 orders per sweep**.
- Calls `provider.fetch_order_payments(gateway_order_id)` for each order.

## 3. State Resolution
- If a `captured` or `authorized` payment is found, applies `_apply_gateway_payment(...)`, marks `last_reconciled_at = now(UTC)`, and updates `PaymentOrder`, `PremiumObligation`, `PaymentReceipt`, and renewal `issuance_pending` if applicable.
- If order `expires_at < now(UTC)` and no valid payment exists, transitions order to `expired` and resets `payment_pending` obligation back to `unpaid` so the customer can retry.
- Returns `ReconciliationSummaryResponse` (`checked_count`, `updated_count`, `still_pending_count`).
