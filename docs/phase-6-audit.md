# AutoInsure AI — Phase 6 Payment System Red-Team and Financial Integrity Audit

**Audit Date:** 2026-11-30  
**Auditor Role:** Independent Principal FinTech Security Engineer, Razorpay Integration Auditor, Financial Data Integrity Specialist, Backend Penetration Tester & QA Architect  
**Scope:**
- `backend/app/modules/payments/*` (`models.py`, `schemas.py`, `state_machine.py`, `provider.py`, `repository.py`, `service.py`, `router.py`, `receipts.py`)
- `backend/alembic/versions/20261130_0008_phase6_payments.py`
- `backend/app/core/config.py`, `backend/app/core/rate_limit.py`
- `frontend/src/pages/PaymentsPage.tsx`, `frontend/src/pages/PaymentDetailPage.tsx`
- `backend/tests/test_payment_gateway.py`, `backend/tests/test_payment_audit.py`, `frontend/src/test/payments.test.tsx`
- `docs/payments/*`

**Overall Release Assessment:** **PASS WITH DOCUMENTED LIMITATIONS**

---

## 1. Executive Summary & Audit Methodology

This audit inspected the actual Phase 6 implementation across 10 security, financial integrity, lifecycle, and operational domains. All Critical and High findings discovered during code inspection were remediated in code and verified with deterministic automated tests (`backend/tests/test_payment_audit.py` — 16 tests; `backend/tests/test_payment_gateway.py` — 23 tests; `frontend/src/test/payments.test.tsx` — 4 tests).

| Severity | Found | Fixed & Verified | Documented / Accepted Limitation |
|---|---|---|---|
| **Critical** | 1 (`P6-AUD-01`) | 1 | 0 |
| **High** | 3 (`P6-AUD-02`, `P6-AUD-03`, `P6-AUD-13`) | 3 | 0 |
| **Medium** | 5 (`P6-AUD-05`, `P6-AUD-06`, `P6-AUD-08`, `P6-AUD-11`, `P6-AUD-14`) | 2 (`P6-AUD-05`, `P6-AUD-06`) | 3 (`P6-AUD-08` ops procedure, `P6-AUD-11` settlement tracking, `P6-AUD-14` category enum) |
| **Low / Info** | 4 (`P6-AUD-04`, `P6-AUD-09`, `P6-AUD-10`, `P6-AUD-12`) | 1 (`P6-AUD-04`) | 3 (`P6-AUD-09`, `P6-AUD-10` compliant, `P6-AUD-12`) |

---

## 2. Ten-Domain Audit Matrix

### Audit 1: Amount & Ownership Integrity
- **Server-computed amounts:** `CreatePaymentOrderRequest` accepts only `policy_id`, `premium_obligation_id`, or `renewal_request_id` (`extra="forbid"`). Any client-supplied amount is rejected at schema validation (`422`). `amount_paise` is derived exclusively from verified `Policy.total_premium_paise` or unexpired `InsuranceQuote.total_premium_paise`.
- **Ownership & IDOR:** All customer endpoints filter by `customer_id == principal.user_id` and return `404` on mismatch.
- **Minor-unit precision:** All monetary DB columns use `BigInteger` paise. `inr_to_paise_exact` rejects `float` and converts via `Decimal`. `P6-AUD-04` replaced remaining `{amount_paise / 100:.2f}` display formatting in notification bodies with integer `paise_to_inr_str()`.
- **Completed obligation & duplicate order guard:** Paid obligations return `409 OBLIGATION_ALREADY_PAID`; `Idempotency-Key` is mandatory and enforced via `uq_payment_orders_customer_idempotency`; active non-expired orders are reused.

### Audit 2: Checkout Security
- **Signature verification:** `POST /api/v1/customer/payments/verify` verifies `HMAC-SHA256(key_secret, f"{order_id}|{payment_id}")` with `hmac.compare_digest` and fetches authoritative status from Razorpay API before updating local state.
- **Mismatched / altered parameters:** `PAYMENT_ORDER_MISMATCH` (`400`) returned if `razorpay_order_id != order.gateway_order_id`.
- **Expired order guard (`P6-AUD-03`):** Fixed gap where expired orders could still be verified; `verify_payment` now checks `order.expires_at < datetime.now(UTC)` and rejects with `409 PAYMENT_ORDER_EXPIRED`.

### Audit 3: Webhook Security & Reliability
- **Raw-body HMAC:** `POST /api/v1/webhooks/razorpay` reads raw bytes (`await request.body()`) prior to JSON parsing and rejects invalid/empty signatures with `400`.
- **Rate limiting (`P6-AUD-13`):** Added IP-level sliding-window rate limit (`300 req / 60s`) on `/api/v1/webhooks/razorpay` to prevent HMAC-exhaustion DoS.
- **Deduplication & retry recovery (`P6-AUD-02`):** Fixed gap where a transient exception during `_dispatch_webhook_event` marked the inbox row `failed` and permanently blocked Razorpay retries via deduplication. Failed inbox rows are now retried on redelivery while `processed` rows remain deduplicated.
- **Amount mismatch audit (`P6-AUD-05`):** Fixed silent return on gateway amount/currency mismatch; now logs warning and writes `webhook_amount_mismatch` to `payment_audit_events`.
- **Guarded state transitions:** `PAYMENT_TRANSITIONS` prevents `payment_captured -> payment_failed` regression on out-of-order events.

### Audit 4: Payment Lifecycle
- State machines (`OBLIGATION_TRANSITIONS`, `ORDER_TRANSITIONS`, `PAYMENT_TRANSITIONS`, `REFUND_TRANSITIONS`) cleanly separate authorization, capture, failure, refund, merchant settlement (`merchant_settlement_status`), and policy renewal issuance (`issuance_pending` vs `renewed`).
- **Settlement limitation (`P6-AUD-11`):** `merchant_settlement_status` defaults to `'pending'` and is not automatically updated via `transfer.settled` / settlement webhooks in Phase 6.

### Audit 5: UPI & QR
- Razorpay Standard Checkout handles UPI Intent (mobile) and Dynamic QR (desktop) natively when enabled via `RAZORPAY_QR_ENABLED` / capabilities.
- Confirmed **UPI Collect / manual VPA collection is NOT implemented** as a fallback or default workflow.
- **Live verification status:** Live UPI Intent and Live Dynamic QR have **not** been tested on live devices/credentials.

### Audit 6: Refund Integrity
- **Concurrent refund race (`P6-AUD-01`, CRITICAL):** Fixed non-atomic `sum_committed_refunds_for_payment` check in `create_refund_request` by acquiring `SELECT ... FOR UPDATE` (`get_payment_by_id_locked`) on `Payment` before computing remaining refundable balance.
- **Concurrent staff double-approval (`P6-AUD-06`, MEDIUM):** Fixed `approve_and_execute_refund` by acquiring `SELECT ... FOR UPDATE` on both `Refund` (`get_refund_by_id_locked`) and `Payment`, and rejecting `processing` status with `409 REFUND_ALREADY_PROCESSING`.
- **Authorization boundary:** Customer refund requests stay in `requested`; execution requires `POST /api/v1/internal/refunds/{refund_id}/approve` with `X-Internal-Service-Token`.

### Audit 7: Renewal Integration
- Expired renewal quotes are rejected with `409 QUOTE_EXPIRED`.
- Captured renewal payments transition `RenewalRequest.request_status` to `issuance_pending` — **never** `renewed`.
- **Limitation:** Actual insurer policy issuance API integration is not yet implemented (`insurance_provider_mode` remains `"unavailable"`).

### Audit 8: Financial Database Integrity
- 8 tables (`premium_obligations`, `payment_orders`, `payment_attempts`, `payments`, `payment_webhook_events`, `refunds`, `payment_receipts`, `payment_audit_events`) enforce `BIGINT` paise, `CHECK` constraints (`amount_paise > 0`, `refunded_amount_paise <= amount_paise`), unique idempotency/gateway constraints, and immutable audit history.
- PostgreSQL RLS enabled on all 7 customer tables (`customer_id = auth.uid()`) and `REVOKE ALL` on `payment_webhook_events` in migration `20261130_0008_phase6_payments.py` (awaiting live PostgreSQL execution).

### Audit 9: UI & Recovery
- `PaymentsPage.tsx` and `PaymentDetailPage.tsx` cover loading, empty history, gateway unavailable, pending verification, failure, success, receipt download, and refund request states.
- Pay Now button is gated strictly by server-returned `eligibility_state === "payment_available"`, preventing a second payment while an obligation is `payment_pending` or `paid`.

### Audit 10: Production Configuration
- `backend/app/core/config.py` blocks `razorpay_test` in `production`, blocks `rzp_test_*` keys in `razorpay_live`, and keeps `key_secret`/`webhook_secret` server-side.
- `docs/payments/production-checklist.md` documents live KYC, HTTPS webhook setup, secret rotation (`P6-AUD-08`), CORS, and reconciliation alerting.

---

## 3. Detailed Findings Register

### `P6-AUD-01` — Concurrent Refund Race Condition (Over-Refund Risk)
- **Severity:** Critical
- **Affected Module:** `backend/app/modules/payments/service.py` (`create_refund_request`), `backend/app/modules/payments/repository.py`
- **Evidence:** `service.py` computed `sum_committed_refunds_for_payment(payment.id)` without acquiring a row lock on `Payment`.
- **Reproduction Steps:** Send two concurrent `POST /api/v1/customer/payments/{id}/refund-requests` requests with distinct `Idempotency-Key` values each requesting 60% of a captured payment.
- **Expected Behaviour:** Second request fails with `409 REFUND_EXCEEDS_CAPTURED`.
- **Actual Behaviour (Pre-Fix):** Both requests could read `committed = 0` simultaneously and insert two `requested` refunds totaling 120% of captured amount.
- **Financial or Security Impact:** Financial loss — cumulative approved refunds could exceed the captured payment amount.
- **Recommended Fix:** Acquire `SELECT ... FOR UPDATE` on the parent `Payment` row (`get_payment_by_id_locked`) before summing committed refunds and inserting the `Refund` row.
- **Required Test:** `TestP6AUD01RefundRaceLock` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **FIXED & VERIFIED** (`get_payment_by_id_locked` added in `repository.py` and invoked in `create_refund_request` and `approve_and_execute_refund`).

### `P6-AUD-02` — Failed Webhook Processing Permanently Blocks Razorpay Retries
- **Severity:** High
- **Affected Module:** `backend/app/modules/payments/service.py` (`process_razorpay_webhook`)
- **Evidence:** `process_razorpay_webhook` returned `ignored_duplicate` for any existing `PaymentWebhookEvent` row regardless of `processing_status == "failed"`.
- **Reproduction Steps:** Trigger a transient failure inside `_dispatch_webhook_event` (inbox saved with `processing_status = "failed"`), then redeliver the identical Razorpay webhook event.
- **Expected Behaviour:** Previously failed events are re-dispatched on retry until processed.
- **Actual Behaviour (Pre-Fix):** Redelivered event hit `if existing is not None: return ignored_duplicate`, permanently dropping `payment.captured`.
- **Financial or Security Impact:** Customer payment captured at Razorpay remains `payment_pending` locally with no receipt or renewal progression.
- **Recommended Fix:** Only deduplicate when `existing.processing_status != "failed"`; when `"failed"`, increment `attempt_count` and re-run `_dispatch_webhook_event`.
- **Required Test:** `TestP6AUD02WebhookRetryAfterFailed` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P6-AUD-03` — Expired Payment Order Accepted During Verification
- **Severity:** High
- **Affected Module:** `backend/app/modules/payments/service.py` (`verify_payment`)
- **Evidence:** `verify_payment` checked `order.gateway_order_id` but never checked `order.expires_at`.
- **Reproduction Steps:** Create an order, wait until `expires_at` passes, and submit valid checkout verification credentials to `POST /api/v1/customer/payments/verify`.
- **Expected Behaviour:** Verification of expired orders is rejected with `409 PAYMENT_ORDER_EXPIRED`.
- **Actual Behaviour (Pre-Fix):** Expired order proceeded to verification and capture.
- **Financial or Security Impact:** Allows stale/expired checkout sessions (and potentially stale quote pricing windows) to be verified after TTL.
- **Recommended Fix:** Enforce `order.expires_at < now_utc` check in `verify_payment` for non-captured orders.
- **Required Test:** `TestP6AUD03ExpiredOrderRejected` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P6-AUD-13` — Missing Rate Limiting on Unauthenticated Webhook Endpoint
- **Severity:** High
- **Affected Module:** `backend/app/modules/payments/router.py` (`razorpay_webhook`)
- **Evidence:** `razorpay_webhook` did not call `rate_limiter.check_and_consume(...)`.
- **Reproduction Steps:** Flood `POST /api/v1/webhooks/razorpay` with invalid signatures from a single IP.
- **Expected Behaviour:** Excessive bursts are throttled with `429 RATE_LIMIT_EXCEEDED`.
- **Actual Behaviour (Pre-Fix):** Every request triggered full body read and HMAC-SHA256 verification without throttling.
- **Financial or Security Impact:** Availability / CPU exhaustion DoS on payment webhook endpoint.
- **Recommended Fix:** Enforce IP-based sliding window limit (`300 req / 60s`) before reading body / verifying signature.
- **Required Test:** `TestP6AUD13WebhookRateLimit` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P6-AUD-05` — Silent Return on Webhook Payment Amount / Currency Mismatch
- **Severity:** Medium
- **Affected Module:** `backend/app/modules/payments/service.py` (`_dispatch_webhook_event`)
- **Evidence:** `if gw_pay.amount_paise != order.amount_paise or gw_pay.currency != order.currency: return` returned silently.
- **Reproduction Steps:** Deliver a valid-signature webhook whose entity `amount` differs from `order.amount_paise`.
- **Expected Behaviour:** Mismatch is rejected AND recorded in `payment_audit_events` + structured logs.
- **Actual Behaviour (Pre-Fix):** Ignored with zero audit trail.
- **Financial or Security Impact:** Conceals tampered or mismatched gateway amounts during incident investigation.
- **Recommended Fix:** Record `webhook_amount_mismatch` audit event and warning log before returning.
- **Required Test:** `TestP6AUD05WebhookAmountMismatchAudit` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P6-AUD-06` — Concurrent Staff Refund Approval Race Condition
- **Severity:** Medium
- **Affected Module:** `backend/app/modules/payments/service.py` (`approve_and_execute_refund`)
- **Evidence:** `get_refund_by_id_internal` loaded `Refund` without a row lock.
- **Reproduction Steps:** Two concurrent `POST /api/v1/internal/refunds/{id}/approve` calls before the first commits `completed`.
- **Expected Behaviour:** Second call is blocked (`409 REFUND_ALREADY_PROCESSING`) or returns completed idempotently.
- **Actual Behaviour (Pre-Fix):** Both calls could invoke `provider.create_refund` at Razorpay.
- **Financial or Security Impact:** Duplicate gateway refund disbursement.
- **Recommended Fix:** Lock both `Refund` (`get_refund_by_id_locked`) and `Payment` (`get_payment_by_id_locked`), and reject `processing` status.
- **Required Test:** `TestP6AUD06DoubleRefundApproval` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P6-AUD-08` — Webhook Secret Rotation Overlap Window
- **Severity:** Medium
- **Affected Module:** `backend/app/modules/payments/provider.py`, `docs/payments/production-checklist.md`
- **Evidence:** Single `RAZORPAY_WEBHOOK_SECRET` validated at a time.
- **Reproduction Steps:** Rotate `RAZORPAY_WEBHOOK_SECRET` while in-flight Razorpay webhooks signed with the previous secret arrive.
- **Expected Behaviour:** Operators follow dual-window/reconciliation recovery procedure.
- **Actual Behaviour:** In-flight webhooks signed with old secret fail HMAC and must be recovered via `/internal/payments/reconcile`.
- **Financial or Security Impact:** Temporary webhook rejection during uncoordinated secret rotation.
- **Recommended Fix:** Documented rotation procedure in `docs/payments/production-checklist.md`; optional future enhancement: `RAZORPAY_WEBHOOK_SECRET_PREV` fallback.
- **Required Test:** `TestP6AUD08WebhookSecretRotation` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **DOCUMENTED**.

### `P6-AUD-11` — Merchant Settlement Status Remains `pending`
- **Severity:** Medium
- **Affected Module:** `backend/app/modules/payments/models.py`, `backend/app/modules/payments/service.py`
- **Evidence:** `Payment.merchant_settlement_status` initializes to `'pending'` and no settlement webhook/poll updates it to `'settled'`.
- **Reproduction Steps:** Capture a payment and inspect `payments.merchant_settlement_status`.
- **Expected Behaviour:** Customer payment capture is distinct from merchant bank settlement.
- **Actual Behaviour:** Correctly remains `'pending'`, but automated settlement reconciliation is deferred to post-merchant-KYC integration.
- **Financial or Security Impact:** Reporting limitation only; does not affect customer obligation or receipt integrity.
- **Recommended Fix:** Integrate Razorpay Settlement API / `settlement.processed` webhook once live merchant account is active.
- **Required Test:** `TestP6AUD11MerchantSettlementStatus` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **DOCUMENTED LIMITATION**.

### `P6-AUD-14` — Unconstrained `payment_method_category` in `VerifyPaymentRequest`
- **Severity:** Medium
- **Affected Module:** `backend/app/modules/payments/schemas.py` (`VerifyPaymentRequest`)
- **Evidence:** `payment_method_category: str | None = Field(default=None, max_length=32)` accepts arbitrary strings `<= 32` chars.
- **Reproduction Steps:** Submit `"unvalidated_cat_val"` in `POST /customer/payments/verify`.
- **Expected Behaviour:** Stored safely as parameterized string; authoritative method comes from Razorpay `fetch_payment`.
- **Actual Behaviour:** Stored on `PaymentAttempt` without enum allowlist, though `Payment.payment_method` uses gateway response.
- **Financial or Security Impact:** Low — cosmetic audit noise only; no SQLi or financial impact.
- **Recommended Fix:** Restrict to `Literal["upi", "card", "netbanking", "wallet", "emi", "unknown"]` in future minor cleanup.
- **Required Test:** `TestP6AUD14PaymentMethodCategoryValidation` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **DOCUMENTED**.

### `P6-AUD-04` — Float Division in Notification Body Strings
- **Severity:** Low
- **Affected Module:** `backend/app/modules/payments/service.py`
- **Evidence:** Five notification bodies used `{amount_paise / 100:.2f}`.
- **Reproduction Steps:** Inspect notification body formatting in `service.py`.
- **Expected Behaviour:** Use integer-based `paise_to_inr_str()` consistently across all monetary formatting.
- **Actual Behaviour (Pre-Fix):** Used float division for display strings (no persisted float math).
- **Financial or Security Impact:** Negligible for INR ranges, but violated strict integer-only formatting convention.
- **Recommended Fix:** Replace with `paise_to_inr_str()`.
- **Required Test:** `TestP6AUD04NoPaiseFloatDivision` in `backend/tests/test_payment_audit.py`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P6-AUD-09`, `P6-AUD-10`, `P6-AUD-12` — Informational Observations
- **`P6-AUD-09` (Low):** `_to_order_response` calls `self.provider.get_capabilities()` per item; acceptable at current page sizes (`<= 20`), cacheable later.
- **`P6-AUD-10` (Info / Compliant):** Confirmed UPI Collect / manual VPA entry is **not** used; Razorpay Standard Checkout handles UPI Intent / QR.
- **`P6-AUD-12` (Low):** `download_receipt_pdf` regenerates PDF deterministically via `build_payment_receipt_pdf` rather than reading `storage_object_key` bytes; safe because receipt fields are immutable, though storing/reading the exact artifact is cleaner for long-term archival.

---

## 4. Evidence-Based Release Assessment

**Verdict:** **PASS WITH DOCUMENTED LIMITATIONS**

| Verification Gate | Verified? | Evidence & Scope |
|---|---|---|
| **Test Mode is verified** | **YES (Mocked HTTP + Real HMAC/DB)** | `test_payment_gateway.py` (23 passed) + `test_payment_audit.py` (16 passed) + `payments.test.tsx` (4 passed) using `RazorpayPaymentProvider`, real HMAC-SHA256 signatures, SQLite DB, and `httpx.MockTransport`. |
| **Live merchant account activation is complete** | **NO** | Pending Razorpay merchant KYC, bank settlement verification, and production environment secrets (`PAYMENT_GATEWAY_MODE` remains `"unavailable"` by default). |
| **Live UPI Intent is verified** | **NO** | Handled by Razorpay Standard Checkout in code; requires live Razorpay Test/Live keys and physical Android/iOS UPI app testing. |
| **Live QR is enabled and verified** | **NO** | `RAZORPAY_QR_ENABLED` defaults to `false`; requires live Razorpay merchant capability activation and desktop scan test. |
| **Cards and net banking are verified** | **NO** | Exposed via Razorpay Standard Checkout capabilities; not exercised against live Razorpay servers. |
| **Webhook recovery is tested** | **YES (Automated)** | Raw-body HMAC validation, deduplication, out-of-order `payment.failed` protection, rate limiting (`P6-AUD-13`), amount mismatch audit (`P6-AUD-05`), and failed-event retry recovery (`P6-AUD-02`) verified in automated tests. Live HTTPS webhook delivery from Razorpay servers is pending deployment. |
| **Refund processing is tested** | **YES (Automated)** | Customer refund request creation, cumulative balance enforcement with `SELECT FOR UPDATE` (`P6-AUD-01`), internal staff approval lock (`P6-AUD-06`), and `409` on uncaptured payments verified in automated tests. |
| **Renewal issuance is integrated** | **NO (Boundary Only)** | Renewal payment capture correctly transitions `RenewalRequest.request_status` to `issuance_pending` (never `renewed`); live insurer policy issuance API (`insurance_provider_mode`) is not yet contracted or integrated. |

### Observed Verification Run (Post-Fixes)
- `ruff check backend/app backend/tests backend/alembic` → `All checks passed!`
- `mypy --config-file backend/pyproject.toml backend/app` → `Success: no issues found in 84 source files`
- `pytest backend/tests -v --tb=short` → **`130 passed, 1 skipped`** (`test_live_postgres_rls_policies` skipped without `TEST_DATABASE_URL`)
- `npm --prefix frontend run test -- --run` → **10 files, 29 passed**
- `npm --prefix frontend run build` → **`tsc -b && vite build` succeeded cleanly (2253 modules)**
