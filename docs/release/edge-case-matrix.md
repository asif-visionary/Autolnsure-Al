# Phase 10 — Edge-Case Verification Matrix

| Category | Edge Case | Root Cause / Control | Verification Status |
|---|---|---|---|
| **Auth / OAuth** | DB driver `ProactorEventLoop` crash on Windows | Switched async engine to `postgresql+asyncpg` | **Verified** (`/api/v1/health/ready` `healthy`) |
| **Auth / OAuth** | GitHub account without verified email | `IdentityService.sync_session` rejects `422`/`403` | **Tested** (`test_auth_and_roles.py`) |
| **RLS / IDOR** | Cross-customer policy/claim/doc/notification access | `customer_id == principal.user_id` + `auth.uid()` RLS | **Tested** (Motor, Health, Life, Phase 9 suites) |
| **Documents** | Double extension, path traversal, MIME mismatch, duplicate SHA-256 | Magic-byte checks, server keys, `409` dedupe | **Tested** (`test_documents_and_ocr.py`, `test_life_insurance.py`) |
| **Payments** | Tampered frontend amount, invalid webhook signature, replay | Server `amount_paise` + raw-body HMAC + `webhook_events` | **Tested** (`test_payment_gateway.py`, `test_payment_audit.py`) |
| **AI Safety** | Prompt injection, cross-customer context leakage, auto-approval | `contains_prompt_injection`, scoped retrieval, advisory-only | **Tested** (`test_insuremate_assistant.py`) |
| **Notifications** | Brevo outage interrupting claim/payment commit | Post-commit `try/except` + bounded retries on `429`/`5xx` | **Tested** (`test_brevo_notifications.py`) |
| **Turnstile** | Expired/reused token, hostname/action mismatch, timeout | Fail-closed `TurnstileService` (`403`/`503`) + widget reset | **Tested** (`test_turnstile_security.py`, `turnstile-security.test.tsx`) |
