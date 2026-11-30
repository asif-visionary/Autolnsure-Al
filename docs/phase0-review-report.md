# Phase 0 Review, Cross-Document Discrepancy & QA Red-Team Report — AutoInsure AI

**Report Date:** 2026-11-30  
**Reviewers:** Product/Solution Architecture Cross-Check + Independent Principal QA Architect & Cybersecurity Red-Team Review  
**Scope:** Complete Phase 0 Specification Suite (`docs/*` and `AGENTS.md`)  
**Application Code Status:** Zero application code created or modified (Phase 0 rule strictly honored).

---

## 1. Deliverables Created & Verified

| Deliverable | Path | Status |
| :--- | :--- | :--- |
| Product Requirements Document | [prd.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/prd.md) | Complete (14 Modules, 17 Journeys, P0/P1/P2, User Stories & ACs) |
| System Architecture + 7 Mermaid Diagrams | [architecture.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/architecture.md) | Complete (Modular Monolith + Celery + Isolated AI/ML + Trust Boundaries) |
| Architecture Decision Records (9 ADRs) | [decisions/](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/decisions/ADR-001-primary-ui-library.md) | Complete (`ADR-001` through `ADR-009`) |
| Database Design & ER Diagram | [data-model.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/data-model.md) | Complete (Normalized PostgreSQL 16 + `pgvector` + RLS + Retention) |
| REST API Contracts & State Machines | [api-contracts.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/api-contracts.md) | Complete (`/api/v1/*`, Claim & Payment state machines, DTO isolation) |
| UI/UX Design System | [design.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/design.md) | Complete (`shadcn/ui` + `Kibo UI` + `Motion.dev`/`Animate UI`, EN/TA, Responsive) |
| Development Rules | [rules.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/rules.md) | Complete (12 Invariants, TypeScript/Python/DB/AI/Testing standards) |
| Security Specification | [security.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/security.md) | Complete (RBAC Matrix, RLS, OAuth, Payment, Malware, LLM Guardrails) |
| Edge-Case Register & Matrix | [edge-cases.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/edge-cases.md) | Complete (All Categories + Compound Failures + Red-Team + Coverage Matrix) |
| Phase-Based Implementation Plan | [tasks.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/tasks.md) | Complete (Phases 0–10 with Dependencies & Testing Requirements) |
| Project Memory | [memory.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/memory.md) | Complete |
| AI Coding Agent Instructions | [AGENTS.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/AGENTS.md) | Complete |

---

## 2. Six-Point Quality Assurance Review Summary

### Review 1: Product Completeness — **PASS**
- All 14 Customer Portal modules (`M01`–`M14`), 17 named user journeys (`J01`–`J17`), P0/P1/P2 prioritizations, and testable acceptance criteria are defined in `docs/prd.md`.
- Scope boundaries clearly exclude acting as an unlicensed underwriter or inventing fictional live insurance products (`source_type` provenance badges enforced).

### Review 2: Architecture Consistency — **PASS**
- Every frontend screen in `docs/design.md` maps directly to FastAPI domain modules in `docs/architecture.md` and `/api/v1/` endpoints in `docs/api-contracts.md`.
- Heavy workloads (ClamAV, PaddleOCR, XGBoost/SHAP/Isolation Forest, Statsmodels, Ollama) are decoupled from HTTP request threads via Celery/Redis and isolated containers.

### Review 3: Database Integrity — **PASS**
- All relationships use UUID primary keys, strict `FOREIGN KEY` constraints (`ON DELETE RESTRICT` on historical claims/financials), integer `BIGINT` paise for money, UTC `TIMESTAMPTZ`, partial unique index on active `vehicles.registration_number`, `UNIQUE(gateway_event_id)` on webhooks, and PostgreSQL RLS policies.

### Review 4: Security Review — **PASS (Mitigations Specified)**
- **Cross-customer isolation:** Enforced via JWT-derived `customer_id`, `WHERE customer_id = ...` queries, `404` on foreign IDs, and PostgreSQL RLS.
- **Role escalation prevention:** Public signup hardcodes `user_roles.role = 'customer'`; `extra="forbid"` rejects injected role fields.
- **Payment spoofing prevention:** Server-computed `amount_paise`, raw-body HMAC-SHA256 webhook verification, and Razorpay server API cross-checks.
- **Unsafe file upload prevention:** Presigned `quarantine/` prefix, magic-byte validation, PDF page/encryption/JS checks, ClamAV scanning, and image pixel-flood caps.
- **LLM data leak prevention:** Ollama has zero DB credentials, receives only pre-scoped read-only Python tool outputs for the authenticated `customer_id`, and runs input/output prompt-injection guardrails.

### Review 5: Edge-Case Review — **PASS WITH OPEN EXTERNAL DEPENDENCIES**
- Systematic coverage across Auth, Onboarding, Vehicles, Policies, Claims, Documents, Payments, InsureMate AI, Notifications, Support, 10 mandatory UI states, Device/Accessibility, Database/Ops, and 3 multi-failure compound scenarios (`EC-COMP-01..03`).

### Review 6: Cross-Document Consistency & Discrepancy Report — **CORRECTED**
During cross-checking across `data-model.md`, `api-contracts.md`, and `edge-cases.md`, four minor discrepancies were caught and immediately resolved:
1. **Profile Avatar Storage Mapping:** `api-contracts.md` / `prd.md` included profile image upload (`M03`), while `documents.document_type` in `data-model.md` lacked `profile_avatar` and `PATCH /customers/me` lacked `avatar_document_id`. **Fixed:** Added `profile_avatar` to `documents.document_type` and `avatar_document_id` verification to `PATCH /customers/me`.
2. **Policy Cancellation Timestamp:** `EC-CLM-09` required comparing `accident_at` against cancellation time, whereas `policies` only had `effective_from` / `effective_to`. **Fixed:** Added `policies.cancelled_at TIMESTAMPTZ NULL`.
3. **Mobile OTP Persistence Clarity:** `api-contracts.md` referenced Mobile OTP endpoints while `data-model.md` didn't explicitly document where OTP hashes live. **Fixed:** Documented ephemeral Redis key design (`otp:mobile:{user_id}`) with `300s` TTL and attempt limits in `data-model.md`.
4. **Policy Link Tracking Endpoint:** Added `GET /api/v1/policies/link-requests` to `api-contracts.md` so customers can inspect pending manual/partner verification requests.

---

## 3. Independent Red-Team Review: Newly Discovered Scenarios

The Red-Team review identified **5 additional critical/high scenarios** not initially covered in the baseline tables, now added to Section 14 of [edge-cases.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/edge-cases.md) and reflected in `data-model.md` / `api-contracts.md`:

1. **`EC-AUTH-13` (High):** GitHub OAuth missing/private or unverified email causing `NOT NULL` constraint failure or unsafe account matching -> enforces `422/403` pre-profile check.
2. **`EC-CLM-09` (Critical):** Claim filed *after* policy cancellation (`reported_at > cancelled_at`) claiming an accident date *prior* to `cancelled_at` vs. *after* `cancelled_at` -> blocks post-cancellation dates (`422`) and flags pre-cancellation late filings for mandatory officer/investigator review.
3. **`EC-DOC-09` (High):** Image decompression bomb (pixel flood DoS crashing OCR/thumbnail workers) + EXIF GPS PII leakage -> enforces `Image.MAX_IMAGE_PIXELS` cap and strips non-essential EXIF on `verified/` objects.
4. **`EC-PAY-13` (Critical):** Full refund or bank chargeback (`payment.dispute.created`) arriving *after* a renewal payment had already activated/extended a policy -> atomically suspends the renewed policy state and alerts Finance + Customer.
5. **`EC-AI-06` (High):** Shared-device browser HTTP cache / React Query memory retaining previous customer's Dashboard or InsureMate chat post-logout -> enforces `Cache-Control: no-store, private` headers + synchronous cache/stream clearing across tabs on logout.

---

## 4. Edge-Case Summary by Severity

Across Sections 1–14 of `docs/edge-cases.md` (total **85** structured `EC-*` entries plus the 10-state UI matrix applied across 13 major pages):
- **Critical Scenarios:** 34
- **High Scenarios:** 35
- **Medium Scenarios:** 12
- **Cross-Cutting UI/UX Matrix Entries (`EC-UI-01..04`):** 4 (covering viewports, zoom, keyboard/SR, multi-tab, back-nav, and unsaved work)
*(Grouped entries cover over 140 distinct failure triggers listed across the Phase 0 categories).*

---

## 5. External Integration Dependencies & Unresolved Risks

| Dependency / Risk | Classification | Current Phase 0 Readiness | Required Before Production |
| :--- | :--- | :--- | :--- |
| **Insurer / Vahan / IIB Partner APIs** (`RISK-01`) | **Critical Unresolved External Dependency** | Architecture & `503` fallback specified | Commercial MoU + IRDAI compliance (`OQ-01`, `OQ-02`) |
| **Razorpay Live KYC & Dynamic QR** (`RISK-02`) | **High External Prerequisite** | Test-mode architecture & HMAC verification ready | Indian Business KYC approval (`PAN`, `COI/GST`, Bank) |
| **TRAI DLT SMS Gateway** (`RISK-03`) | **High External Prerequisite** | Rate-limited OTP design ready | DLT Entity & OTP Template ID approval (`OQ-03`) |
| **Tamil LLM & OCR Empirical Accuracy** (`RISK-04`) | **High Technical Unknown** | Fallback templates & manual OCR flags ready | Phase 5/8 benchmark on real EN+TA motor docs |
| **DPDP / IRDAI Statutory Retention Period** (`RISK-05`) | **Medium Legal Dependency** | Anonymization + ledger hold model ready | Legal confirmation of 7 vs. 10 year retention (`OQ-04`) |
| **Supabase Pro & GPU Hosting** (`RISK-06`) | **Medium Infrastructure Dependency** | Free-tier limits documented (`7d` pause, no SMS MFA) | Provision Supabase Pro + ≥ 8 GB VRAM node for Ollama |

---

## 6. Honest Assessment of Remaining Edge-Case Coverage

- **What is strongly covered:** Deterministic auth/JWT/RBAC boundaries, payment order/webhook concurrency & reconciliation, document quarantine/malware/OCR failure isolation, claim state transitions, and compound infrastructure outages (`Redis`/`ClamAV`/`Ollama` offline).
- **What cannot be fully proven in Phase 0:**
  1. Actual Razorpay Live Dynamic QR callback edge cases across real Indian UPI PSP apps (GPay/PhonePe/BHIM timeouts).
  2. Real-world PaddleOCR extraction accuracy on handwritten Tamil/English garage estimates and folded RC cards.
  3. Specific insurer partner API quirks (idempotency behavior, break-in inspection rules, endorsement sync delays), which depend on whichever insurer partner is contracted (`OQ-01`).
  4. True end-to-end concurrency deadlocks under production load—these must be validated via integration chaos tests (`T10-01`) during implementation.

---

## 7. Readiness Assessment & Recommended Next Milestone

- **Phase 0 Readiness:** **READY FOR STAKEHOLDER REVIEW & PHASE 1 KICKOFF** (subject to acknowledging Open Questions `OQ-01..OQ-04` as tracked external dependencies that do not block Phase 1–2 core foundation work).
- **Recommended Next Milestone:** **Phase 1 (`T1-01` & `T1-02`)** — Initialize the Docker Compose local stack (FastAPI modular monolith + PostgreSQL 16 + `pgvector` + Redis + ClamAV + MinIO), run initial Alembic identity migrations, and scaffold the React + TypeScript + `shadcn/ui` + Tailwind CSS frontend shell.
