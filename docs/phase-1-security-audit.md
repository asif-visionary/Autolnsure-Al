# AutoInsure AI — Phase 1 Authentication Red-Team & QA Security Audit

**Audit Date:** 2026-11-30  
**Scope:** Reviews 1–7 across React auth UI, Supabase Auth config, FastAPI JWT/RBAC, Alembic PostgreSQL migrations & RLS, OTP/MFA, Session revocation, Policy Linking, Environment/Logging, and Test Quality.  
**Verification State:** Post-remediation backend checks (`ruff check app tests` 0 errors, `mypy app` 0 errors across 34 source files, `pytest -v` 32 passed, 1 skipped `test_live_postgres_rls_policies`) and frontend checks (`tsc --noEmit` 0 errors, `vitest run` 5 files / 16 passed, `vite build` clean).

---

## Executive Release Assessment

**Verdict:** **Pass with documented limitations** (for code-level authentication controls); **Not yet production-ready** until the live external gates (`AUD-06`, `AUD-07`, `AUD-08`, `AUD-09`) are executed against live Supabase, PostgreSQL, SMTP, DLT SMS, Redis, and headless Chromium.

---

## Findings Register

### `AUD-01` — User-Mutable `user_metadata.email_verified` Fallback in JWT Extraction
- **Severity:** Critical
- **Affected Component:** `backend/app/core/security.py` (`_extract_email_verified`)
- **Evidence / Reproduction:** Initial Phase 1 code fell back to `payload["user_metadata"]["email_verified"]`. In Supabase Auth, authenticated clients can mutate `user_metadata` via `supabase.auth.updateUser({ data: { email_verified: true } })`, allowing email-verification bypass.
- **Impact:** Account onboarding bypass and potential pre-hijacking/policy-linking on an unverified email.
- **Recommended Correction:** Read verification status strictly from Supabase-controlled top-level `email_verified` or `app_metadata.email_verified`; ignore `user_metadata` completely.
- **Required Test:** `backend/tests/test_security_audit_redteam.py::test_user_metadata_email_verified_spoofing_rejected`
- **Status:** **Fixed & Verified**

### `AUD-02` — Unverified OAuth Email Acceptance & Client-Asserted Security Events
- **Severity:** High
- **Affected Component:** `backend/app/modules/identity/service.py` (`IdentityService.sync_session`, `record_client_auth_event`), `frontend/src/pages/AuthCallbackPage.tsx`
- **Evidence / Reproduction:** Unverified OAuth emails could trigger profile provisioning if `email_verified` was false, and `POST /api/v1/auth/events` previously trusted client-supplied event claims such as `mfa_challenge_passed` on `aal1` tokens.
- **Impact:** Pre-hijacking risk on unverified provider emails and forged audit logs.
- **Recommended Correction:** Block `sync_session` with `403 UNVERIFIED_OAUTH_EMAIL` when `claims.email_verified` is false; require server-side JWT proof (`aal2`, `email_verified`, `phone`) before accepting corresponding events on `POST /api/v1/auth/events`; route `!ctx.email_verified` to `/verify-email` on OAuth callback.
- **Required Test:** `test_unverified_oauth_email_blocked_from_provisioning`, `test_forged_client_auth_events_rejected_without_jwt_proof`
- **Status:** **Fixed & Verified**

### `AUD-03` — AAL2 MFA Bypass for MFA-Enrolled Users & Admin Role Escalation Window
- **Severity:** High
- **Affected Component:** `backend/app/core/security.py` (`require_roles`, `require_aal2`), `backend/app/modules/identity/models.py` (`CustomerProfile.mfa_enrolled`), `backend/app/modules/identity/router.py` (`assign_user_role`)
- **Evidence / Reproduction:** A user enrolled in TOTP MFA could call protected FastAPI endpoints directly using an `aal1` JWT if the browser bypassed `/mfa/challenge`. Admin role assignment lacked an explicit `require_aal2` dependency.
- **Impact:** MFA bypass on backend APIs and single-factor admin role assignment.
- **Recommended Correction:** Persist server-side `mfa_enrolled` on `customer_profiles`; reject `aal1` tokens (`403 MFA_REQUIRED`) inside `require_roles(..., enforce_mfa_if_enrolled=True)` when `mfa_enrolled=True`; enforce `require_aal2` on `/admin/users/{user_id}/role`.
- **Required Test:** `test_mfa_enrolled_customer_blocked_with_aal1_token`, `test_admin_role_assignment_requires_aal2`
- **Status:** **Fixed & Verified**

### `AUD-04` — Concurrent Verified Policy-Link Race, Unexpired Challenges & Direct Profile INSERT Grant
- **Severity:** High
- **Affected Component:** `backend/app/modules/policy_links/service.py`, `backend/alembic/versions/20261130_0001_phase1_identity_onboarding.py`, `backend/app/modules/identity/service.py`
- **Evidence / Reproduction:** Concurrent `/policy-links` requests could race on `uq_policy_link_verified_ref` causing unhandled `500 IntegrityError`; challenge verification did not reject `expires_at < now`; duplicate phone sync needed explicit `409`; `customer_profiles` allowed direct `INSERT` grant to `authenticated`.
- **Impact:** Unhandled 500s / stale verification challenge replay / direct profile creation bypassing backend `/auth/session-sync`.
- **Recommended Correction:** Catch `IntegrityError` and return generic `409`; return `410 POLICY_LINK_EXPIRED` when `now > expires_at`; return `409 PHONE_IN_USE` on duplicate phone sync; revoke direct `INSERT` on `customer_profiles` from `authenticated`.
- **Required Test:** `test_expired_policy_link_and_max_attempts_enforced`, `test_policy_link_ownership_conflict_and_idor_blocked`
- **Status:** **Fixed & Verified**

### `AUD-05` — Sub-Second Session Revocation Skew, QR SVG Injection & Missing Magic-Link UI
- **Severity:** Medium
- **Affected Component:** `backend/app/modules/identity/service.py`, `backend/app/core/security.py`, `frontend/src/pages/SecuritySettingsPage.tsx`, `frontend/src/pages/LoginPage.tsx`
- **Evidence / Reproduction:** PyJWT rejects future `iat` (`ImmatureSignatureError`), while microsecond `sessions_revoked_after` values could collide with integer-second `iat`. `SecuritySettingsPage.tsx` rendered MFA QR SVG via `dangerouslySetInnerHTML`.
- **Impact:** Same-second false lockouts after `logout-all`; potential DOM XSS vector on SVG injection.
- **Recommended Correction:** Truncate `sessions_revoked_after` microseconds (`replace(microsecond=0)`) and check `claims.iat <= revoked_after`; render TOTP QR via `<img src="data:image/svg+xml;utf8,..." />`; expose Magic-Link OTP form cleanly on `LoginPage.tsx`.
- **Required Test:** `test_logout_all_revokes_prior_tokens_immediately`, `auth-pages.test.tsx` (magic-link UI test)
- **Status:** **Fixed & Verified**

### `AUD-06` — Live External Auth Providers (Supabase, OAuth, Custom SMTP, DLT SMS OTP) Unverified
- **Severity:** High
- **Affected Component:** Supabase Auth project, Google/GitHub/Microsoft OAuth apps, SMTP sender, Indian TRAI/DLT SMS gateway
- **Evidence / Reproduction:** No live Supabase project credentials, SMTP server, or DLT SMS credentials exist in this local workspace. All frontend OAuth/OTP/MFA tests mock `@/lib/supabase`.
- **Impact:** Live email delivery, PKCE redirect allowlist behavior, SMS OTP delivery, and TOTP factor enrollment/recovery against live Supabase remain unverified until staging provisioning.
- **Recommended Correction:** Provision staging Supabase project, configure exact redirect URL allowlists, SPF/DKIM/DMARC custom SMTP, and approved Indian DLT SMS provider per `docs/setup-guide.md`.
- **Required Test:** Live staging E2E walkthrough across signup, Google/GitHub OAuth, phone OTP, and TOTP challenge/recovery.
- **Status:** **Unresolved — External Dependency**

### `AUD-07` — Live PostgreSQL RLS Execution Skipped Without Running Database
- **Severity:** High
- **Affected Component:** `backend/alembic/versions/20261130_0001_phase1_identity_onboarding.py`, `backend/tests/test_rls_policies.py::test_live_postgres_rls_policies`
- **Evidence / Reproduction:** Docker daemon and local PostgreSQL (`localhost:5432`) are unavailable in this workstation environment (`TEST_DATABASE_URL` unset), causing `test_live_postgres_rls_policies` to be `SKIPPED` in Pytest (`32 passed, 1 skipped`).
- **Impact:** Live PostgreSQL `SET LOCAL ROLE anon/authenticated` policy evaluation is verified by migration SQL assertions and SQLite integration tests only, not executed against Postgres yet.
- **Recommended Correction:** Run `TEST_DATABASE_URL=postgresql+asyncpg://... pytest tests/test_rls_policies.py -v` in CI or local Postgres container.
- **Required Test:** `test_live_postgres_rls_policies` passing with 0 skips.
- **Status:** **Unresolved — Local DB Runtime Absent**

### `AUD-08` — Single-Process Rate Limiter Fallback & Missing Turnstile CAPTCHA Enforcement
- **Severity:** Medium
- **Affected Component:** `backend/app/core/rate_limit.py` (`InMemorySlidingWindowLimiter`)
- **Evidence / Reproduction:** `REDIS_URL` is optional and the active implementation uses an in-process dictionary sliding window without distributed Redis backend or Turnstile CAPTCHA widget verification on auth endpoints.
- **Impact:** Multi-worker API deployments would not share rate-limit counters; automated bot signup/OTP abuse lacks CAPTCHA friction.
- **Recommended Correction:** Configure Redis sliding-window rate limiting and enable Cloudflare Turnstile verification in Supabase Auth + `/auth/events` before production.
- **Required Test:** Distributed Redis rate-limit integration test + CAPTCHA challenge test.
- **Status:** **Unresolved — Operational Production Hardening**

### `AUD-09` — Real Headless Browser Execution (Playwright Chromium) & Additional Auth Page Tests
- **Severity:** Medium
- **Affected Component:** `frontend/tests/e2e/*.spec.ts`, Vitest coverage (`OnboardingPage`, `ResetPasswordPage`, `VerifyEmailPage`, `SecuritySettingsPage`)
- **Evidence / Reproduction:** `playwright.cmd test --list` discovered 4 tests across 2 spec files, but Chromium binaries are not installed locally in `%LOCALAPPDATA%\ms-playwright`. Additionally, Vitest verifies 16 mocked tests across 5 files; full multi-tab live browser `BroadcastChannel` and password-reset token replay require real Supabase + Chromium.
- **Impact:** Real browser rendering/E2E network flows are verified only by TypeScript, Vite build, and jsdom Vitest suites so far.
- **Recommended Correction:** Install Chromium (`npx playwright install chromium`) in CI and execute full `playwright test` against staging.
- **Required Test:** CI Playwright Chromium pass across Phase 1 & Phase 2 E2E suites.
- **Status:** **Unresolved — Browser Binary Absent Locally**
