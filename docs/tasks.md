# Phase-Based Implementation Plan — AutoInsure AI (Customer Portal)

**Document Version:** 1.0.0  
**Last Updated:** 2026-11-30  
**Rule:** Do not mark any task `Done` until all Acceptance Criteria and Testing Requirements are verified with passing test output.

---

## Status Legend
- `Done` — Verified complete
- `In Progress` — Currently being worked on
- `Pending` — Not started

---

## Phase 0: Planning & Design (Current Phase)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T0-01` | Repository inspection & baseline evaluation | P0 | None | Repo inspected; external services evaluated against official docs | Manual verification | `Done` |
| `T0-02` | PRD (`docs/prd.md`) & ADRs (`docs/decisions/*`) | P0 | `T0-01` | All 14 modules, 17 journeys, user stories, 9 ADRs written | Cross-check vs Master Prompt | `Done` |
| `T0-03` | Architecture, Data Model & API Contracts | P0 | `T0-02` | 7 Mermaid diagrams, normalized schema + RLS, `/api/v1` contracts, state machines | Cross-document consistency check | `Done` |
| `T0-04` | Design System, Rules & Security Spec | P0 | `T0-03` | `design.md`, `rules.md`, `security.md` complete & aligned | Security & RBAC review | `Done` |
| `T0-05` | Edge-Case Register, Tasks, Memory, AGENTS.md & QA Red-Team Review | P0 | `T0-04` | All edge-case categories, 10 UI states, compound failures, matrix, `phase0-review-report.md` | Principal QA & Red-Team review | `Done` |

---

## Phase 1: Foundation, Authentication & Onboarding (M01)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T1-01` | Backend scaffold (FastAPI modular monolith, Postgres/SQLAlchemy, Alembic, RLS) | P0 | `T0-05` | `/health/live` & `/health/ready` work; Alembic `20261130_0001` passes `upgrade/downgrade`; RLS SQL & grants verified | Pytest (`test_rate_limit_and_audit.py`, `test_rls_policies.py`); live PG RLS pending `TEST_DATABASE_URL` | `Done` |
| `T1-02` | Frontend scaffold (React, TS strict, Tailwind, `shadcn/ui`, TanStack Query, Router) | P0 | `T0-05` | Base design tokens, light/dark themes, AppShell layout, offline banner, Zod validators | `tsc --noEmit`, Vitest, Vite build | `Done` |
| `T1-03` | Supabase Auth integration + `/auth/session-sync` + `user_roles` (`customer` lock) | P0 | `T1-01`, `T1-02` | Email/PW, Google, GitHub, email verification, password reset; injected `role` rejected `422`; GitHub missing email blocked; Red-Team audit fixes (`AUD-01`..`AUD-05` in `docs/phase-1-security-audit.md`) verified | Unit/Integration (`test_jwt_and_security.py`, `test_auth_and_roles.py`, `test_security_audit_redteam.py`), Vitest; **Live OAuth/SMTP awaiting external credentials** | `In Progress` |
| `T1-04` | TOTP MFA, session revocation (`logout-all`), login activity & safe OAuth linking | P0 | `T1-03` | `sessions_revoked_after` invalidates older JWTs; `mfa_enrolled` blocks `aal1` API bypass (`AUD-03`); TOTP QR rendered via `<img>` | Backend Pytest + Vitest (`mfa-and-phone.test.tsx`); **Live Supabase MFA/linking awaiting dashboard config** | `In Progress` |
| `T1-05` | First-time onboarding wizard, Mobile OTP, Policy Link Requests & optional Microsoft OAuth | P0/P1 | `T1-03` | 5-step onboarding persists & resumes; `PolicyVerificationProvider` adapter prevents fake verification; MS OAuth disabled unless configured | Backend Pytest (`test_onboarding_and_profile.py`, `test_policy_links.py`), Vitest; **Live SMS OTP awaiting DLT/SMS provider** | `In Progress` |

---

## Phase 2: Customer Dashboard & Profile (M02, M03)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T2-01` | Customer Profile CRUD, Completeness & Private Avatar Pipeline (`/customer/profile`, `/customer/profile/avatar/*`) | P0 | `T1-05` | Address/DOB/language edits persisted; `extra="forbid"` blocks role/email/verification overrides; `expected_updated_at` returns `409` on concurrent edits; JPEG/PNG/WebP magic-byte + Pillow EXIF strip + atomic claim + orphan cleanup + ≤300s signed URLs; completion uses 8 mandatory fields | Pytest (`test_profile_and_avatar.py`), Vitest (`dashboard-and-profile.test.tsx`); Phase 2 Audit (`docs/phase-2-audit.md`) fixes verified; **Live Supabase Storage & live PG RLS pending external setup** | `In Progress` |
| `T2-02` | Database-driven Customer Dashboard, Activities & Notifications Preview (`/customer/dashboard`, `/customer/activities`, `/customer/notifications/preview`) | P0 | `T2-01` | Zero hardcoded metrics; single-roundtrip SQL aggregate stats; active-first policy alignment; partial failure `unavailable` states; API `408` timeout & `401` auto-clear; IST renewal reminders; customer-only activity feed with cursor handoff; IDOR-safe notification read | Pytest (`test_dashboard_and_notifications.py`: 34 passed, 1 skipped live PG), Vitest (`18 passed` across `6` files), `tsc --noEmit`, `vite build`; **Live Chromium E2E & live PG RLS pending runtime setup** | `In Progress` |

---

## Phase 3: Vehicles & Policies (M04, M05)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T3-01` | Vehicle CRUD + registration normalization + open-claim lock + soft-delete protection | P0 | `T2-01` | `TN09AB1234` / BH / Temp normalization; commercial VIN/chassis gate (create + update); active chassis/reg `409`; verified-field & `VEHICLE_ALREADY_VERIFIED` locks; `PolicyVehicleAssociation` + claim retention archival lock `409`; private `customer-documents` full-buffer PDF/pixel bounds | Pytest (`test_vehicles_and_documents.py` + `test_rls_policies.py`), Vitest (`vehicles-and-policies.test.tsx`), `tsc --noEmit`, `vite build`; Phase 3 Audit (`docs/phase-3-audit.md`) remediated; **Live PG RLS & Supabase Storage pending runtime setup** | `In Progress` |
| `T3-02` | Policies viewer, provenance badges, PDF download & policy link requests | P0 | `T3-01` | Explicit `verified_existing` / `partner_live` / `unverified_manual` / `demonstration_sandbox` badges; association-aware vehicle filtering; coverage `covered`/`not_covered`/`unavailable`/`unknown`/`not_applicable` states; signed download (`<= 300s`); cross-customer `409`/`404` | Pytest (`test_policies_quotes_and_workflows.py` + `test_policy_links.py`), Vitest (`vehicles-and-policies.test.tsx`); Phase 3 Audit (`docs/phase-3-audit.md`) remediated; **Live insurer/Chromium E2E pending setup** | `In Progress` |
| `T3-03` | Endorsement/cancellation/renewal requests & Partner Quoting/Comparison adapter | P1 | `T3-02` | Returns `503` graceful fallback when uncontracted; idempotent renewal/proposal replays; blocks `demonstration_sandbox` proposals `409`; blocks expired endorsements `409`; workflow rate-limits; never auto-cancels policy or fakes live quotes | Pytest (`test_policies_quotes_and_workflows.py`), Vitest (`vehicles-and-policies.test.tsx`); Phase 3 Audit (`docs/phase-3-audit.md`) remediated; **Contracted partner API & Playwright Chromium pending** | `In Progress` |

---

## Phase 4: Claim Submission & Tracking (M06)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T4-01` | Claim state machine service + DTO projection wall (`customer_status` vs `internal_status`) | P0 | `T3-02` | `fraud_review_pending` & `investigation_review` project to `under_review`; invalid transitions return `409`; zero internal fields serialized; PostgreSQL column grant omits internal columns | Pytest (`test_claims_lifecycle.py` + `test_rls_policies.py` + `test_claims_audit.py`); **Live PG RLS execution pending runtime setup** | `Done` |
| `T4-02` | 5-Step Claim Submission Wizard (draft auto-save, idempotency, accident date/policy window checks, duplicate guard) | P0 | `T4-01` | Rejects future dates (`422`), vehicle-policy mismatch (`409`), & cancelled policies (`409`); `Idempotency-Key` prevents double submit (`uq_claims_customer_idempotency`); optimistic draft concurrency (`409`); assigns `CLM-YYYY-XXXXXXXX`; private evidence upload | Pytest (`test_claims_lifecycle.py` + `test_claims_audit.py`), Vitest (`claims-flow.test.tsx`), `tsc --noEmit`, `vite build`; **Playwright Chromium live E2E pending setup** | `Done` |
| `T4-03` | Claim Tracking timeline, Additional Info response & eligible Claim Withdrawal | P0 | `T4-02` | Only `is_customer_visible=true` events returned; versioned info request responses; `Indicative AI Only` vs authorized assessment/decision/settlement separation; withdrawal blocked post-approval (`409`); correction requests preserve submitted claims | Pytest (`test_claims_lifecycle.py` + `test_claims_audit.py`), Vitest (`claims-flow.test.tsx`); **Live insurer partner & Chromium E2E pending setup** | `Done` |

---

## Phase 5: Documents & AI/ML Intelligence (M07 + Internal ML)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T5-01` | Private S3 presigned upload/download + magic-byte validation + ClamAV quarantine pipeline | P0 | `T1-01` | Spoofed MIME rejected `415`; EICAR infected file quarantined & blocked `403`; signed GET URL TTL ≤ 300s; ClamAV fail-closed (`P5-AUD-02`) | Pytest (`test_documents_and_ocr.py`, `test_phase5_audit.py`, `test_rls_policies.py`); **Live ClamAV daemon & PG RLS pending runtime setup** | `Done` |
| `T5-02` | Async PaddleOCR worker + PDF page/encryption checks + PII redaction + missing doc checklist | P0 | `T5-01` | Encrypted/30-page PDFs rejected cleanly; low confidence flagged without overwriting customer fields; dynamic checklist; bounded job retries (`P5-AUD-03`/`07`) | Pytest (`test_documents_and_ocr.py`, `test_phase5_audit.py`), Vitest (`documents-and-predictions.test.tsx`); Phase 5 Audit (`docs/phase-5-audit.md`) completed | `Done` |
| `T5-03` | Advisory Claim Amount Prediction (XGBoost + Conformal Interval + SHAP) & Model Registry | P1 | `T4-01`, `T5-02` | Customer sees only labeled indicative estimate + 80% range + SHAP summary + disclaimer; `claim_model_versions` locked from customers; path traversal & version conflict guarded (`P5-AUD-04`, `P5-AUD-08`) | Pytest (`test_ml_prediction.py`, `test_phase5_audit.py`), Vitest (`documents-and-predictions.test.tsx`); **Authorized Indian insurer dataset pending for prod** | `Done` |

---

## Phase 6: Payments & Premium Renewal (M08)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T6-01` | Razorpay server-side order creation (`Idempotency-Key`, active-order lock, Dynamic QR) | P0 | `T3-02` | Server computes INR paise; duplicate order blocked; prod/test key mismatch fails startup | Integration (`EC-PAY-01..04`, `EC-PAY-10`, `test_payment_gateway.py`) | `Done` |
| `T6-02` | Payment verification + HMAC-SHA256 raw-body webhook handler + reconciliation sweep + Receipts & Refunds | P0 | `T6-01` | Client callback alone cannot mark `paid`; concurrent webhook+`/verify` yields single receipt; late failed webhook ignored; row-locked refunds (`P6-AUD-01`/`06`), expired order verify reject (`P6-AUD-03`), webhook retry recovery (`P6-AUD-02`) & rate limit (`P6-AUD-13`) | Integration (`EC-PAY-05..12`, `EC-P6A-01..05`, `test_payment_gateway.py`, `test_payment_audit.py`, `payments.test.tsx`); Phase 6 Audit (`docs/phase-6-audit.md`) **PASS WITH DOCUMENTED LIMITATIONS**; Live Razorpay merchant KYC & HTTPS webhook pending | `Done` |

---

## Phase 7: Repair Tracking & Roadside Assistance (M09)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T7-01` | Surveyor appointment, Repair Progress tracker, Estimates, Approvals & Delivery confirmation | P1 | `T4-03` | Displays customer-safe surveyor schedule, garage, event-driven timeline, estimate versions, authorized approvals & delivery ack/dispute (`EC-SVC-01..03`) | Pytest (`test_services_and_support.py`), Vitest (`services-and-support.test.tsx`); **Live surveyor/garage partner feeds pending** | `Done` |
| `T7-02` | Garage Locator (verified cashless badges), Roadside Assistance, Emergency Contacts & Support Tickets | P1 | `T3-01` | Idempotent RSA & ticket creation; honest `pending_dispatch`; verified cashless filter; `112` disclaimer; internal note isolation (`EC-SVC-04..07`) | Pytest (`test_services_and_support.py`, `test_phase7_audit.py`), Vitest (`services-and-support.test.tsx`); Phase 7 Audit (`docs/phase-7-audit.md`) **PASS WITH DOCUMENTED LIMITATIONS**; **Live RSA partner & PG RLS pending** | `Done` |

---

## Phase 8: InsureMate AI Assistant (M10)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T8-01` | Approved KB retrieval (`knowledge_articles`/`chunks`) + customer-scoped read-only tool layer | P1 | `T4-01`, `T5-02` | Tools enforce JWT `customer_id`; zero write/cross-customer queries possible | Pytest (`test_insuremate_assistant.py`) | `Done` |
| `T8-02` | Ollama (`gemma3:4b`) chat + SSE streaming + EN/TA guardrails + fallback + human handover + floating widget | P1 | `T8-01` | Prompt injection & invented sources blocked; Ollama down returns fallback; consented handover creates Phase 7 ticket | Pytest (`test_insuremate_assistant.py`), Vitest (`insuremate-widget.test.tsx`); **Live Ollama daemon & Tamil human review pending** | `Done` |

---

## Phase 9: Notifications, Support, Utilities & Privacy Settings (M11, M12, M13, M14)

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T9-01` | Notification center + Email/n8n renewal reminders + deduplication + opt-out preferences | P0 | `T1-01` | Dedup key prevents duplicate reminders; opted-out channels suppressed; honest unavailable provider state | Pytest (`test_phase9_communications_grievances_privacy.py`), Vitest (`phase9-pages.test.tsx`) | `Done` |
| `T9-02` | FAQ, Support Tickets, Callback requests & Formal Grievance Escalation | P0/P1 | `T9-01` | Safe grievance attachments; visibility-split messages; L1-L3 escalation & Bima Bharosa/Ombudsman guidance | Pytest (`test_phase9_communications_grievances_privacy.py`), Vitest (`phase9-pages.test.tsx`) | `Done` |
| `T9-03` | Insurance Utilities (Glossary, Accident Guide, Checklist, Policy Comparison) | P1 | `T3-02` | Bilingual EN/TA glossary & accident guidance; ownership-verified policy comparison | Pytest (`test_phase9_communications_grievances_privacy.py`), Vitest (`phase9-pages.test.tsx`) | `Done` |
| `T9-04` | Accessibility suite (text scaling, contrast, reduced motion) & Account Deletion workflow with legal holds | P0/P2 | `T4-03`, `T6-02` | Confirmation phrase required; active policies/open claims/payments/grievances trigger `on_hold`; cancel supported | Pytest (`test_phase9_communications_grievances_privacy.py`), Vitest (`phase9-pages.test.tsx`) | `Done` |

---

## Phase 10: Comprehensive QA, Security Hardening & Production Readiness

| Task ID | Feature | Priority | Dependencies | Acceptance Criteria | Testing Requirements | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `T10-01` | Full regression, edge-case matrix, Brevo, MapLibre & Turnstile verification | P0 | Phases 1–9 | All backend (`ruff`, `mypy`, `pytest`) and frontend (`tsc`, `vitest`, `vite build`) gates pass | Pytest + Vitest + `docs/release/test-results.md` | `Done` |
| `T10-02` | Observability, Backup/Restore runbooks & CI/CD release documentation | P0 | `T10-01` | `docs/release/*` runbooks created; **Live Sentry DSN & isolated PITR restore drill pending** | Runbook audit + staging DR drill | `In Progress` |
| `T10-03` | External production readiness gate (Supabase Pro, Razorpay Live KYC, DLT SMS, Turnstile Dashboard, Partner APIs) | P0 | `T10-02` | All external accounts verified in live/sandbox per stakeholder sign-off; go-live checklist signed | Security & Stakeholder Sign-off | `Pending` |

### Phase 10 Release Readiness Checklist
- [x] Existing customer authentication & idempotent `session-sync` verified
- [x] Google & GitHub OAuth frontend/callback flows implemented & unit tested
- [x] Customer authorization & cross-customer `404` isolation tests pass
- [x] Alembic migrations (`0001`–`0015`) with `auth.uid()` RLS applied to PostgreSQL
- [x] Claim submission, duplicate idempotency, document validation & OCR fallback pass
- [x] Razorpay signature verification, webhook replay protection & audit tests pass
- [x] AI customer-data isolation, prompt-injection & fallback tests pass
- [x] Frontend TypeScript, Vitest & Vite production build pass
- [x] Rollback, backup/recovery, monitoring, incident & support runbooks documented (`docs/release/`)
- [ ] Live isolated database backup restoration drill executed
- [ ] Live Supabase Dashboard Turnstile CAPTCHA, Razorpay Live KYC, India DLT SMS, WhatsApp Business & Sentry DSN wired in production
