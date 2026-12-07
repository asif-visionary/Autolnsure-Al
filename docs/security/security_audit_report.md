# Security Audit Report — AutoInsure AI

**Date:** 2026-12-07  
**Scope:** Full-repository security audit (Frontend, FastAPI Backend, Supabase Auth, PostgreSQL RLS, Storage, AI/OCR, Logging, Deployment)

## 1. Baseline Controls Verified
- **JWT Verification (`backend/app/core/security.py`):** Asymmetric JWKS (`RS256`/`ES256`), `exp`, `nbf`, `iss`, `aud = authenticated`, `sessions_revoked_after` check, and DB-backed `user_roles` lookup (never trusts `user_metadata` for roles or `email_verified`).
- **Frontend XSS & Secret Isolation:** Zero `dangerouslySetInnerHTML`, `eval()`, `new Function()`, or `SUPABASE_SERVICE_ROLE_KEY` references in `frontend/src/`.
- **AI Safety (`backend/app/modules/assistant/safety.py`):** Deterministic prompt-injection screening, `customer_id` server binding, prohibited-field redaction (`fraud_review_flagged`, `fraud_anomaly`, `investigator_notes`, `reserve_forecast`).
- **Storage Quarantine:** Private buckets (`customer-avatars`, `customer-documents`), magic-byte checks, PDF `/Encrypt` rejection, optional fail-closed ClamAV, and short-lived signed URLs (`<= 300s`).

## 2. Findings & Severity

| Finding ID | Severity | Affected Component | Root Cause | Status |
| :--- | :--- | :--- | :--- | :--- |
| `SEC-01` | `HIGH` | `acc_pass.txt`, `docs/acc_pass.txt`, `.gitignore` | Development demo credential files tracked in Git and missing from `.gitignore`. | `PARTIAL` (`.gitignore` updated; `git rm --cached` + rotation pending outside sandbox) |
| `SEC-02` | `HIGH` | `backend/app/modules/payments/finance_service.py`, `finance_router.py`, `core/config.py` | Payout webhook silently fell back to hardcoded `"sandbox_payout_webhook_secret"` if `RAZORPAY_WEBHOOK_SECRET` was unset; `/webhooks/payouts` lacked IP rate limiting; `notification_webhook_secret` default was not blocked in production. | `PASS` |
| `SEC-03` | `HIGH` | `backend/alembic/versions/20261206_0016`..`20261207_0027` | 64 operational/staff/admin/finance/SLA/notification tables created without explicit `ENABLE ROW LEVEL SECURITY` and `REVOKE ALL FROM PUBLIC, anon, authenticated`. | `PASS` (migration `20261207_0028` added; live DB execution pending) |
| `SEC-04` | `MEDIUM` | `backend/app/modules/staff/rbac.py` | `PRIVILEGED_MFA_ROLES` only enforced `aal2` when `staff_profile` existed with `mfa_required=True`. | `PASS` (enforced for all `PRIVILEGED_MFA_ROLES` in `staging`/`production`) |
| `SEC-05` | `MEDIUM` | `backend/app/main.py` | `/api/v1/` responses omitted `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security`. | `PASS` |
| `SEC-06` | `MEDIUM` | `backend/app/core/logging.py` | `scrub_sensitive_fields` only redacted top-level keys, not nested dicts/lists or Aadhaar/PAN/webhook secrets. | `PASS` |
| `SEC-07` | `LOW` | `sla_service.py`, `finance_service.py` | Production `assert isinstance(...)` statements (Ruff `S101`) removable under `python -O`. | `PASS` |
