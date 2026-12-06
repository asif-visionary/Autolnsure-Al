# AutoInsure AI — Repository Audit Bug Report

**Audit Date:** 2026-12-06  
**Scope:** Full-stack repository (`frontend/`, `backend/`, `api/`, `alembic/`, `supabase/`, `.github/`, `vercel.json`)

## Severity Summary

| Severity | Found | Fixed in Code | Remaining (Requires Migration / Infra / External Config) |
|---|---:|---:|---:|
| **P0 — Critical** | 3 | 1 | 2 |
| **P1 — High** | 5 | 4 | 1 |
| **P2 — Medium** | 6 | 3 | 3 |
| **P3 — Low** | 3 | 3 | 0 |

---

## Detailed Findings

### P0 — Critical

1. **`BUG-P0-01` — PostgreSQL RLS & `autoinsure_app` Grants Block Staff, Internal Workers, and Webhooks**
   - **Files:** `backend/alembic/versions/20261130_0013_runtime_role_and_default_privileges.py:43-48`, `supabase/tests/01_roles_and_grants.sql:39-46`
   - **Root Cause:** `autoinsure_app` lacks grants on webhook tables (`payment_webhook_events`, `notification_webhook_events`, `claim_provider_events`, `service_integration_events`), and `FORCE ROW LEVEL SECURITY` (`customer_id = auth.uid()`) has no staff/admin policy.
   - **Status:** **Remaining (Migration Strategy Required)** — Requires a dedicated non-destructive PostgreSQL migration defining staff/service role policies or a separate privileged worker/webhook DB role.

2. **`BUG-P0-02` — Health & Life Product Catalog Seeding & Audit Logs Under PostgreSQL RLS**
   - **Files:** `backend/alembic/versions/20261201_0014_health_insurance_module.py`, `20261201_0015_life_insurance_module.py`, `backend/app/modules/health/service.py`, `backend/app/modules/life/service.py`
   - **Root Cause:** `autoinsure_app` only has `SELECT` on `health_insurance_products`/`life_insurance_products`, while `ensure_reference_catalogue()` attempts `INSERT` on `GET /products`, and `*_audit_logs` have RLS enabled with zero policies.
   - **Status:** **Remaining (Migration Strategy Required)** — Seed reference products inside Alembic migrations and add `INSERT`/`SELECT` policies for `*_audit_logs`.

3. **`BUG-P0-03` — Health & Life Claim Document Uploads Bypassed Magic-Byte & Malware Screening**
   - **Files:** `backend/app/modules/health/service.py`, `backend/app/modules/life/service.py`
   - **Root Cause:** `upload_claim_document` trusted client `content_type` without calling `validate_document_bytes` or `scan_bytes_clamav`.
   - **Fix Applied:** Wired `validate_document_bytes` (magic-byte + SVG/script rejection) and `scan_bytes_clamav` into both `HealthInsuranceService.upload_claim_document` and `LifeInsuranceService.upload_claim_document`.
   - **Validation:** `backend/tests/test_audit_fixes.py::test_health_and_life_upload_reject_spoofed_magic_bytes` passed (`HTTP 415`).

### P1 — High

4. **`BUG-P1-01` — Motor Claim Evidence Upload Skipped ClamAV Scan**
   - **File:** `backend/app/modules/claims/service.py:693-702`
   - **Fix Applied:** Added `scan_bytes_clamav(raw_bytes, self.settings)` before `promote_to_verified`, raising `422 MALWARE_DETECTED` and quarantining/deleting infected objects.

5. **`BUG-P1-02` — Refund Over-Approval Race Against `processing` Refunds**
   - **File:** `backend/app/modules/payments/service.py:1182`
   - **Fix Applied:** Added `sum_committed_refunds_for_payment(payment.id)` check alongside `refunded_amount_paise` before executing Razorpay refund.

6. **`BUG-P1-03` — Concurrent `verify_payment` Calls Could Raise Unhandled `IntegrityError`**
   - **File:** `backend/app/modules/payments/service.py:648`
   - **Fix Applied:** Wrapped `await self.db.flush()` in `try/except IntegrityError`, rolling back and re-fetching the existing `Payment` row by `gateway_payment_id`.

7. **`BUG-P1-04` — Unrate-Limited Public Health/Life KB Chat Endpoints**
   - **Files:** `backend/app/modules/health/router.py`, `backend/app/modules/life/router.py`
   - **Fix Applied:** Added IP-hashed sliding-window rate limiting (`30 req / 60s`) via `rate_limiter.check(...)`.

8. **`BUG-P1-05` — Notification/Roadside/Repair Webhook Secrets Not Enforced in `APP_ENV=production`**
   - **File:** `backend/app/core/config.py:103-104, 141`
   - **Status:** **Remaining** — Requires coordinating production secrets in Vercel Dashboard before enforcing non-empty checks in `get_settings()`.

### P2 — Medium

9. **`BUG-P2-01` — Naive vs. Aware `datetime` Comparison in `PaymentsService`**
   - **File:** `backend/app/modules/payments/service.py`
   - **Fix Applied:** Added `_as_utc()` helper and normalized `policy.effective_to` and `quote.expires_at` comparisons.

10. **`BUG-P2-02` — ML Feature Engineering Overwrote `0` Deductible With Default ₹1,000**
    - **File:** `backend/app/modules/intelligence/features.py:118`
    - **Fix Applied:** Changed `policy_deductible_paise or 100_000` to `100_000 if policy_deductible_paise is None else policy_deductible_paise`.
    - **Validation:** `backend/tests/test_audit_fixes.py::test_ml_features_preserve_zero_deductible` passed.

11. **`BUG-P2-03` — Unmasked Vehicle Registration Number Sent to LLM Context**
    - **File:** `backend/app/modules/assistant/tool_registry.py:201`
    - **Fix Applied:** Masked `registration_number` (`TN09****1234`) in `get_my_vehicles`.
    - **Validation:** `backend/tests/test_audit_fixes.py::test_assistant_get_my_vehicles_masks_registration` passed.

12. **`BUG-P2-04` — Missing React `ErrorBoundary` & Missing Mobile Nav Link**
    - **Files:** `frontend/src/components/ErrorBoundary.tsx`, `frontend/src/App.tsx`, `frontend/src/components/PublicHeader.tsx`
    - **Fix Applied:** Added `ErrorBoundary` wrapping `AppRoutes` and added `Health Insurance` link to mobile navigation drawer.

13. **`BUG-P2-05` — `DashboardPage` Imported `motion/react` (~146 kB Bundle Overhead)**
    - **File:** `frontend/src/pages/DashboardPage.tsx`
    - **Fix Applied:** Replaced `motion.div` / `MotionConfig` with Tailwind CSS `transition-opacity duration-200`, reducing `DashboardPage` chunk from `170.72 kB` (`56.27 kB` gzip) to `24.32 kB` (`6.66 kB` gzip).

14. **`BUG-P2-06` — In-Memory Rate Limiter Only / N+1 Queries / PDF Receipt `supabase_storage` Skip / Unused `TurnstileService`**
    - **Status:** **Remaining** — Documented for next optimization & infrastructure sprint (Redis-backed limiter, `selectinload` batching in `PaymentsService`/`IntelligenceService`, `supabase_storage` PDF receipt upload, wiring `TurnstileService` on backend auth routes).

### P3 — Low

15. **`BUG-P3-01` — React `act(...)` Warnings in `payments.test.tsx`** — **Fixed** (wrapped callbacks in `await act(async () => ...)`).
16. **`BUG-P3-02` — `backend/.env.example` Drift & Concrete Supabase Ref** — **Fixed** (replaced `nbrrvlrplwjzhbhgnaip` with `your-project-ref`, added Phase 5–9 + Turnstile + Gemini vars, created root `.env.example` and `README.md`).
17. **`BUG-P3-03` — Vercel Rewrite Path Loss & FastAPI Zero-Config Catch-All** — **Fixed locally** in `vercel.json` (`"framework": null`, `?__vercel_path=/api/$1`) and `api/index.py` (`_VercelRewritePathMiddleware`); pending push & Vercel Dashboard confirmation.
