# Phase 6 Payment Test Cases & Acceptance Mapping

| Test Suite | Test Case | Acceptance Criterion / Edge Case |
|---|---|---|
| `backend/tests/test_payment_gateway.py` | `test_paise_conversion_*` | Exact `Decimal` INR→paise; rejects `float` (`INVALID_MONETARY_TYPE`) & non-positive amounts |
| `backend/tests/test_payment_gateway.py` | `test_order_state_transitions_*`, `test_payment_state_machine_captured_cannot_go_to_failed` | Guarded state machines block invalid transitions & captured→failed downgrades |
| `backend/tests/test_payment_gateway.py` | `test_unavailable_provider_all_methods_raise`, `test_create_order_gateway_unavailable_returns_503` | Safe `unavailable` default fails cleanly (`503 PAYMENT_GATEWAY_UNAVAILABLE`) |
| `backend/tests/test_payment_gateway.py` | `test_razorpay_checkout_signature_*`, `test_razorpay_webhook_signature_*` | Constant-time HMAC-SHA256 verification for checkout & raw-body webhooks |
| `backend/tests/test_payment_gateway.py` | `test_create_order_guards_and_idempotency` | Unverified/zero-amount policy blocks (`409`/`422`), `Idempotency-Key` replay, active order reuse, IDOR (`404`) |
| `backend/tests/test_payment_gateway.py` | `test_checkout_verify_receipt_refund_and_idor` | Tampered signature (`400`), order mismatch (`400`), capture + paid + PDF receipt (`%PDF-`), over-refund block (`409`), partial refund idempotency & staff approval |
| `backend/tests/test_payment_gateway.py` | `test_webhook_hmac_dedup_and_late_failed_protection` | Invalid/empty webhook (`400`), `payment.captured`, duplicate `gateway_event_id` (`ignored_duplicate`), late `payment.failed` ignored |
| `backend/tests/test_payment_gateway.py` | `test_renewal_payment_moves_to_issuance_pending_and_blocks_expired_quote` | Expired quote blocked (`409 QUOTE_EXPIRED`); renewal payment moves to `issuance_pending` (never `renewed`) |
| `backend/tests/test_payment_gateway.py` | `test_receipt_unavailable_for_pending_payment`, `test_internal_endpoints_require_token_and_work` | Pending payment receipt blocked (`409`); internal endpoints enforce `X-Internal-Service-Token` (`403`) |
| `backend/tests/test_payment_gateway.py` | `test_phase6_rls_payment_tables` | Verifies RLS enabled + `select_own` on 7 tables and `REVOKE ALL` on `payment_webhook_events` |
| `frontend/src/test/payments.test.tsx` | All 4 UI tests | Gateway unavailable alert, obligation Pay Now vs disabled Paid button, history search/filter, detail audit timeline, receipt button & Zod refund validation |
