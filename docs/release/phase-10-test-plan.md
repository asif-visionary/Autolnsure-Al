# Phase 10 — Master Test & Release Readiness Plan

**Version:** 1.0.0  
**Target Platform:** AutoInsure AI (Motor, Health, Life Insurance + Shared Platform)

## Test Scope & Release Gates
1. **Authentication, RBAC & Turnstile:** Email/PW, Google/GitHub OAuth, TOTP MFA, session revocation, `auth.uid()` RLS, Cloudflare Turnstile Siteverify (`backend/tests/test_auth_and_roles.py`, `test_jwt_and_security.py`, `test_turnstile_security.py`, `frontend/src/test/auth-pages.test.tsx`, `turnstile-security.test.tsx`).
2. **Customer Data Ownership & RLS:** Cross-customer isolation (`404` on foreign IDs) across Motor, Health, Life, Documents, Payments, Notifications, and AI (`test_rls_policies.py`, `test_security_audit_redteam.py`).
3. **Claims, Documents & OCR:** State machine transitions, idempotency, magic-byte/size/filename validation, SHA-256 deduplication, OCR fallback (`test_claims_lifecycle.py`, `test_documents_and_ocr.py`).
4. **Payments & Reconciliation:** Server-computed `amount_paise`, Razorpay HMAC-SHA256 webhooks, replay protection (`test_payment_gateway.py`, `test_payment_audit.py`).
5. **AI, ML & Mapping:** InsureMate prompt-injection & data-isolation tests, `IsolationForest` / ML predictor tests, MapLibre + OSRM + Overpass tests (`test_insuremate_assistant.py`, `test_ml_prediction.py`, `test_staff_portals_and_ml.py`, `maplibre-map.test.tsx`).
6. **Communications:** Brevo Email/SMS/WhatsApp adapter, retry/error classification, and webhook delivery updates (`test_brevo_notifications.py`).
