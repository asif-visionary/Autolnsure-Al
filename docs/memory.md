# Project Memory — AutoInsure AI

**Last Updated:** 2026-12-01  
**Current Project Stage:** Phases 0–9 Complete + Public Website, 10 Comprehensive Car & Bike Insurance Guides, 5-Role Navigation & RBAC, Staff/Fraud (`IsolationForest`)/Reserve Estimation Backend, Lighthouse Optimization, **Health Insurance Management Module** (`20261201_0014`), **Life Insurance Management Module** (`20261201_0015`), **Brevo Transactional Notifications**, **MapLibre GL JS + OpenFreeMap**, **Cloudflare Turnstile Security Integration**, and **Google Gemini (`gemini-2.5-flash` via `google-genai`) + Ollama Dual-Provider InsureMate AI** Implemented — Live DLT SMS templates, live WhatsApp Business sender activation, live Razorpay KYC, live ClamAV, and Supabase Dashboard Turnstile CAPTCHA toggle pending before production  
**Current Architecture Version:** v2.0.4  

---

## 1. Completed Planning Work
- Inspected greenfield workspace (`AutoInsure AI`); confirmed zero prior code or conflicting docs.
- Verified external service capabilities, free-tier limits, licensing, and regulatory prerequisites (Supabase Auth/Storage, Razorpay UPI Intent/Dynamic QR/KYC, PaddleOCR Apache 2.0, Ollama Gemma 3 4B VRAM, Sentry free tier, n8n SUL, India Vahan/IIB partner access).
- Created full Phase 0 specification suite:
  - `docs/prd.md` (14 Customer Modules, 17 User Journeys, User Stories, Acceptance Criteria)
  - `docs/architecture.md` (Modular Monolith + Celery + Isolated AI/ML + 7 Mermaid Diagrams)
  - `docs/decisions/ADR-001` through `ADR-009`
  - `docs/data-model.md` (Normalized PostgreSQL 16 + `pgvector` + RLS + Retention)
  - `docs/api-contracts.md` (`/api/v1/` REST contracts + Claim & Payment state machines)
  - `docs/design.md` (UI/UX Design System using `shadcn/ui`, `Kibo UI`, `Motion.dev`/`Animate UI`, EN/TA, Responsive specs)
  - `docs/rules.md` (Strict Engineering & AI Safety Rules)
  - `docs/security.md` (Threat Model, RBAC, IDOR/CSRF/XSS, Malware/Webhook/LLM protections)
  - `docs/edge-cases.md` (15-field Edge-Case Register + Compound Failures + Coverage Matrix + Risk Register)
  - `docs/tasks.md` (Phases 0–10 Task Breakdown)
  - `AGENTS.md` (Root AI Developer Governance)

---

## 2. Key Architectural & Product Decisions Made
1. **UI System:** `shadcn/ui` + Tailwind CSS as sole primary system; selective `Kibo UI` and `Motion.dev`/`Animate UI` (`ADR-001`).
2. **Auth:** Supabase Auth (OAuth PKCE + Email/PW + TOTP MFA) + FastAPI JWT verification + PostgreSQL `user_roles` (`customer` locked on signup) + `sessions_revoked_after` (`ADR-002`).
3. **Database:** PostgreSQL 16 + `pgvector` + RLS + integer minor units (`BIGINT` paise INR) + UTC timestamps (`ADR-003`).
4. **Backend:** Python 3.11+ FastAPI Modular Monolith (12 domains) + Celery/Redis 4-queue workers + ClamAV + PaddleOCR + XGBoost/SHAP/Isolation Forest/Statsmodels (`ADR-004`, `ADR-007`).
5. **Payments:** Razorpay with server-computed amounts, mandatory HMAC-SHA256 raw-body webhooks, idempotency keys, and 2-minute reconciliation sweeps (`ADR-005`).
6. **Storage:** Private S3-compatible bucket with `quarantine/` -> ClamAV -> `verified/` flow and ≤ 300s signed URLs (`ADR-006`).
7. **AI/LLM:** Self-hosted Ollama (`gemma3:4b` primary, `qwen` candidate) in private VPC with deterministic Python read-only customer-scoped tools; CrewAI rejected (`ADR-008`, `ADR-009`).

---

## 3. Active Assumptions
- **A-01:** Initial market is India (`INR`, IST display, Indian RC formats, English + Tamil).
- **A-02:** Live insurer quoting/Vahan/IIB adapters remain feature-flagged off (`503` graceful fallback) until formal partner contracts are signed.
- **A-03:** GPU node (≥ 8 GB VRAM) will be available for Ollama in staging/production; deterministic fallbacks cover CPU/outage scenarios.

---

## 4. Unresolved Questions & Open Risks
- **OQ-01:** Contracted insurer/aggregator partner(s) for live quotes, NCB, and policy verification.
- **OQ-02:** Operating license model (single insurer portal vs. IRDAI web aggregator/broker vs. insurer SaaS).
- **OQ-03:** Approved Indian TRAI DLT SMS vendor/templates for Mobile OTP.
- **OQ-04:** Legal sign-off on exact statutory retention period (7 vs. 10 years) post-account deletion.
- **Risks Tracked:** `RISK-01` (Partner APIs), `RISK-02` (Razorpay Live KYC lead time), `RISK-03` (DLT SMS), `RISK-04` (Tamil LLM/OCR accuracy), `RISK-05` (Retention duration), `RISK-06` (Supabase Free 7-day pause).

---

## 5. Task Status Snapshot & Phase 1–4 Progress
- **Completed:** `T0-01`..`T0-05` (Phase 0); `T1-01` & `T1-02`; Phase 1 Red-Team Security Audit remediation (`docs/phase-1-security-audit.md`, findings `AUD-01`..`AUD-05` fixed & tested); Phase 2 Independent QA & Security Audit remediation (`docs/phase-2-audit.md`, findings `P2-AUD-01`..`P2-AUD-05` fixed & tested); Phase 3 Independent QA & Security Audit remediation (`docs/phase-3-audit.md`, findings `P3-AUD-01`..`P3-AUD-07` fixed & tested); **Phase 4 Independent QA & Security Audit** (`docs/phase-4-audit.md`, findings `P4-AUD-01`..`P4-AUD-07` — 1 Critical + 3 High fixed, 2 Medium documented, all 73 backend tests passing). `T4-01`, `T4-02`, `T4-03` → **Done**. **Phase 5 Red-Team Document Intelligence & ML Audit** (`docs/phase-5-audit.md`, findings `P5-AUD-01`..`P5-AUD-13` — Critical & High fixed/verified, 4 Medium/Low documented, 9 audit tests in `test_phase5_audit.py`). `T5-01`, `T5-02`, `T5-03` → **Done**. **Phase 6 Payment Gateway Integration & Security Audit** (`docs/phase-6-audit.md`, `docs/payments/*`) — Razorpay Standard Checkout (UPI Intent, Dynamic QR, Cards, NetBanking), server-side `paise` obligations, HMAC-SHA256 checkout & raw-body webhook verification, guarded state transitions, refunds, PDF receipts, reconciliation endpoint, and RLS migration `20261130_0008`. `T6-01`, `T6-02` → **Done** (live Razorpay Test/Live credentials & HTTPS webhook URL pending).
- **In Progress (Code Complete, Audited & Locally Verified; External Credentials / Live PG / Chromium Pending):**
  - `T1-03`..`T1-05`: Auth/OAuth/MFA/Onboarding/Policy Links (live Supabase project, SMTP, DLT SMS pending).
  - `T2-01` & `T2-02`: Customer Profile Management, Private Avatar Pipeline (`customer-avatars`), and Database-Driven Customer Dashboard (`/dashboard`).
  - `T3-01`: Vehicle Management & Document Vault (`/vehicles`, `/vehicles/:id`, `/api/v1/customer/vehicles/*`) — Indian RTO/BH/Temp normalization, encrypted/hashed VIN/chassis/engine fields, commercial VIN/chassis retention, active chassis conflict check (`409`), locked verified identity (`409`) & verification downgrade lock, `PolicyVehicleAssociation`-aware archival lock (`409`), and quarantine-to-verified private `customer-documents` upload/download (`<= 300s`).
  - `T3-02` & `T3-03`: Insurance Policy Portfolio, Coverage Breakdown, Documents, Renewal/Endorsement/Cancellation Workflows, Quotes/Comparison, and Proposal Gates (`/policies`, `/policies/:id`, `/policies/quotes`, `/api/v1/customer/policies/*`, `/quotes/*`, `/proposals/*`) — `InsuranceProviderAdapter` (`unavailable` default), idempotent renewal & proposal replays, sandbox-quote proposal block (`409`), expired-policy endorsement guard (`409`), and workflow request rate limiting.
- **Database Migrations Tested:** `20261130_0001` through `20261130_0007_phase5_documents_and_ml.py` passed Alembic `upgrade`/`downgrade`/`upgrade` on SQLite (`test_alembic_upgrade_and_downgrade_sqlite`). PostgreSQL RLS + `claims`/`vehicles` column restrictions + `claim_model_versions` revoke + `storage.objects` policies verified by migration SQL assertions; live PostgreSQL execution awaits `TEST_DATABASE_URL`.
- **Latest Verified Local Test Results:**
  - Backend: `ruff check backend/app backend/tests backend/alembic` (`All checks passed!`), `mypy --config-file backend/pyproject.toml backend/app` (`Success: no issues found in 103 source files`), `pytest backend/tests -v` (**`148 passed, 1 skipped`** in `62.66s` — `test_live_postgres_rls_policies` skipped without `TEST_DATABASE_URL`).
  - Frontend: `tsc --noEmit` (0 errors), `vitest run` (`12` files, `34` passed), `vite build` (`2263` modules, built cleanly in `8.34s`), `playwright test --list` (`7` tests in `5` files discovered; Chromium binary not installed locally).
- **Phase 6 Red-Team Audit Fixes Applied (`docs/phase-6-audit.md`):**
  - `P6-AUD-01` (CRITICAL) & `P6-AUD-06` (MEDIUM): Acquired `SELECT ... FOR UPDATE` row locks (`get_payment_by_id_locked`, `get_refund_by_id_locked`) in `create_refund_request` and `approve_and_execute_refund` + rejected `processing` double-approval (`409 REFUND_ALREADY_PROCESSING`).
  - `P6-AUD-02` (HIGH): Allowed redelivery retry of `failed` webhook inbox events instead of returning `ignored_duplicate`.
  - `P6-AUD-03` (HIGH): Enforced `order.expires_at` TTL check in `verify_payment` (`409 PAYMENT_ORDER_EXPIRED`).
  - `P6-AUD-13` (HIGH): Added IP-level sliding-window rate limit (`300 req / 60s`) on `POST /api/v1/webhooks/razorpay`.
  - `P6-AUD-05` (MEDIUM): Recorded `webhook_amount_mismatch` audit events + warning log instead of silent return.
  - `P6-AUD-04` (LOW): Replaced `{amount_paise / 100:.2f}` display formatting in notification bodies with integer `paise_to_inr_str()`.
- **Phase 5 Implemented Artifacts & Configuration:**
  - OCR: `PaddleOCRProvider` (`paddleocr 3.7.0`, `pypdfium2 5.15.2`, `en` verified; `ta` experimental).
  - ML Model: `claim_amount_predictor` (`v1.0.0-synth`, `XGBRegressor` selected over Ridge/RF/GBR on temporal validation split; unseen test `MAE = 5,591.35 INR`, `RMSE = 7,337.95 INR`, `R² = 0.9824`, `80.28%` conformal coverage; synthetic baseline strictly for pipeline validation until authorized insurer dataset is provided).
- **Phase 4 Audit Fixes Applied:**
  - `P4-AUD-01` (CRITICAL): State machine now validates actual `target_internal` (`awaiting_insurer_registration`/`insurer_registered`) not phantom `"submitted"` label.
  - `P4-AUD-02` (HIGH): `list_claims` uses `batch_count_open_info_requests()` — single GROUP BY query replaces N+1 loop.
  - `P4-AUD-03` (HIGH): `list_info_requests` uses `batch_list_info_responses()` — single IN query replaces N+1 loop.
  - `P4-AUD-04` (HIGH): Migration `20261130_0006` adds 6 missing indexes on claim child tables.
  - `P4-AUD-05` (MEDIUM): `expires_at=None` after upload URL creation now raises `STORAGE_MISCONFIGURATION` immediately.
  - `P4-AUD-07` (MEDIUM): `list_claim_documents` refactored to use single `ClaimsService` instance.

---

## 6. Next Recommended Action
1. Begin **Phase 5** (`T5-01` Document Intelligence pipeline, `T5-02` PaddleOCR + PDF worker, `T5-03` AI/ML advisory models) — Phase 4 audit gate is signed off.
2. Provision Supabase project (Auth, OAuth, custom SMTP, private `customer-avatars` & `customer-documents` buckets, DLT SMS) and start PostgreSQL (`infra/docker-compose.yml` or staging DB) to run `TEST_DATABASE_URL=... pytest tests/test_rls_policies.py -v` with 0 skips.
3. Install Playwright Chromium (`npx playwright install chromium`) in CI/staging and execute live browser E2E suites across Phases 1–4 (`auth-onboarding.spec.ts`, `dashboard-and-profile.spec.ts`, `vehicles-and-policies.spec.ts`, `claims.spec.ts`).
4. Contract authorized insurer/aggregator APIs if live quotes/issuance/claims registration are needed in production (`insurance_provider_mode` stays `"unavailable"` by default).

---

## 7. Phase 10 Release Hardening, Zod Remediation & CI/CD Fixes (2026-12-01)
- **Zod Vulnerability Remediation (`GHSA-mrhx-c7xc-m3w5` / CWE-770, High):**
  - Upgraded `zod` from `3.25.76` (`^3.24.1`) to `^4.6.7` (`4.6.7`) and `@hookform/resolvers` from `^3.9.1` to `^5.9.2` (`5.9.2`) in `frontend/package.json` and `frontend/package-lock.json`.
  - Updated `z.literal(true, { errorMap: ... })` -> `z.literal(true, { message: ... })` in `frontend/src/lib/validators.ts` and `useForm<z.input<typeof vehicleCreateSchema>, unknown, VehicleFormValues>` in `frontend/src/pages/VehiclesPage.tsx`.
  - Verified `npm audit --omit=dev --audit-level=high` (`0` vulnerabilities), `npx tsc --noEmit` (`0` errors), `npx vitest run` (`23` files, `86 passed`), and `npm run build` (`8.50s`).
  - Upgraded `vitest` from `2.1.9` (`^2.1.8`) to `^4.1.12` (`4.1.12`) in `frontend/package.json` / `frontend/package-lock.json` (with constructor mock fix in `frontend/src/test/maplibre-map.test.tsx`), resolving all `6` dev-only advisories (`vitest`, `@vitest/mocker`, `tinypool`, `vite@5.4.21`, `vite-node`, `esbuild@0.21.5`) without a Vitest 5 major upgrade; `npm audit` now reports `0` vulnerabilities across all `341` packages.
- **SAST & SCA CI/CD Hardening (`.github/workflows/security-sast.yml`):**
  - Replaced `semgrep scan --config auto` (which failed with `exit code 1` when metrics are off) with explicit rulesets (`p/python`, `p/typescript`, `p/react`, `p/security-audit`, `--metrics=off --error --sarif --output reports/semgrep.sarif`).
  - Decoupled Bandit (`bandit -r backend/app api -f json -o reports/bandit.json`), Ruff/Mypy, and `pip-audit` (`-r requirements.txt` and `./backend` without `|| true`) using `if: ${{ !cancelled() }}` so downstream scanners still execute and upload reports even if an earlier scanner fails, while preserving mandatory failure gates.
  - Upgraded `github/codeql-action/*` from `@v3` to `@v4` and tightened frontend production SCA gate to `--audit-level=high`.
- **Vercel Deployment Configuration (`vercel.json`):**
  - Confirmed `buildCommand: "cd frontend && npm ci && npm run build"`, `outputDirectory: "frontend/dist"`, `api/index.py` Python 3.12 entrypoint, and `/api/(.*)` + SPA rewrites; Vercel Dashboard Root Directory must be `.` (empty / repository root). Remote CI and live Vercel deployment verification remain pending push and dashboard confirmation.
- **Role-Based Demo Accounts Seeder (`scripts/seed_demo_accounts.py`):**
  - Implemented idempotent 14-account dev/test seeder (`ENABLE_DEMO_ACCOUNTS=true`, blocked in `production`/`staging`) writing verified credentials only to git-ignored `default_credentials.txt` (template in `default_credentials.example.txt`), mapping `Authorised Reviewer` to existing `claims_officer` with `claims_authority_limit_paise=50_000_000`, and fixing `super_admin` redirect in `frontend/src/lib/roles.ts` to `/super-admin/dashboard`. Live Supabase provisioning for accounts #2–#14 awaits `SUPABASE_SERVICE_ROLE_KEY` and `DATABASE_URL` in `backend/.env`.
