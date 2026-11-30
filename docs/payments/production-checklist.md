# Phase 6 Production Readiness Checklist

Before switching `PAYMENT_GATEWAY_MODE` from `unavailable` / `razorpay_test` to `razorpay_live`:

- [ ] **Merchant KYC & Bank Settlement:** Razorpay merchant account KYC approved and settlement bank account verified.
- [ ] **Live Credentials Configured:** `RAZORPAY_LIVE_KEY_ID` (must NOT start with `rzp_test_`), `RAZORPAY_LIVE_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` set in secrets manager; `INTERNAL_SERVICE_TOKEN` rotated from dev default.
- [ ] **Environment Guard Verified:** `APP_ENV=production` rejects `razorpay_test` and rejects `rzp_test_` keys at startup.
- [ ] **HTTPS Webhook Endpoint Registered:** Public HTTPS endpoint `https://<api-domain>/api/v1/webhooks/razorpay` configured in Razorpay Dashboard for `payment.captured`, `payment.authorized`, `payment.failed`, `refund.processed`, and `refund.failed`.
- [ ] **Payment Methods Confirmed:** UPI Intent, Dynamic UPI QR, Credit/Debit Cards, and NetBanking enabled on merchant account.
- [ ] **Capture Mode Confirmed:** `RAZORPAY_CAPTURE_MODE=automatic` verified against Razorpay dashboard auto-capture settings.
- [ ] **Reconciliation Cron Active:** Periodic scheduler calling `POST /api/v1/internal/payments/reconcile` with `X-Internal-Service-Token` every 2–5 minutes.
- [ ] **PostgreSQL RLS Applied:** Migration `20261130_0008_phase6_payments.py` applied on production PostgreSQL with RLS verified via `TEST_DATABASE_URL=... pytest tests/test_rls_policies.py`.
