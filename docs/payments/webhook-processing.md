# Phase 6 Webhook Processing (`POST /api/v1/webhooks/razorpay`)

## 1. Raw-Body Signature Verification
1. Reject empty payloads (`400 EMPTY_WEBHOOK_BODY`).
2. Read raw HTTP bytes via `await request.body()` before JSON parsing.
3. Verify `X-Razorpay-Signature` via `HMAC_SHA256(razorpay_webhook_secret, raw_body)` using constant-time `hmac.compare_digest`. Invalid or missing signatures return `400 INVALID_WEBHOOK_SIGNATURE` without modifying business state.

## 2. Durable Deduplication Inbox (`payment_webhook_events`)
- Event key: `(gateway, gateway_event_id)` backed by `uq_payment_webhook_gateway_event`.
- Event ID sourced from `X-Razorpay-Event-Id` header or deterministic SHA-256 fallback of raw payload.
- Duplicate deliveries return `200 OK` with `processing_status: "ignored_duplicate"` without re-running state transitions.

## 3. Event Dispatch & Out-of-Order Protection
- `payment.captured`, `payment.authorized`: Fetches/validates order linkage and advances `Payment`, `PaymentOrder`, and `PremiumObligation` (`paid`), generates receipt PDF, and moves renewal to `issuance_pending` (never `renewed`).
- `payment.failed`: Checks `can_transition(PAYMENT_TRANSITIONS, current, "payment_failed")` — **if already `payment_captured`, the late failure event is safely ignored**.
- `refund.processed`, `refund.failed`: Updates `Refund` status and cumulative `refunded_amount_paise` on `Payment`.
