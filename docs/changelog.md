# AutoInsure AI — Audit & Hardening Changelog

## 2026-12-06 — Motor Insurance ML Inference & Claim Risk Assessment System
- **Database Migration (`20261206_0019_motor_ml_inference_tables.py`):**
  - Added `motor_ml_model_registry`, `motor_ml_processing_jobs`, `motor_claim_predictions`, `motor_fraud_assessments`, `motor_reserve_estimates`, and `motor_ml_review_events` with RLS on PostgreSQL.
- **Motor ML Orchestrator & Adapters (`backend/app/modules/motor/ml/`):**
  - Implemented `MotorClaimMLOrchestrator`, trusted SHA-256 `model_loader.py`, `MotorMLModelRegistryService`, `feature_pipeline.py` (with data provenance), `input_validation.py`, `output_validation.py`, and independent adapters for Claim Prediction (`claim_amount_v1.0.0-synth.joblib`), Fraud Risk (`IsolationForest` + rules), and Reserve Estimation (`deterministic_reserve_v1`).
  - Enforced partial-success (`PARTIALLY_COMPLETED`), idempotent job creation, and separate human review persistence (`motor_ml_review_events`).
- **APIs & Portals:**
  - Added `/api/v1/motor/claims/{claim_id}/ml-*`, `/api/v1/staff/motor/claims/{claim_id}/ml-review`, `/api/v1/admin/ml/operations`, and `/api/v1/admin/ml/registry/{registry_id}/status`.
  - Added `MotorClaimMLPanel` in `StaffClaimsSection.tsx` (with `"AI-generated assessment — human review required."`) and Motor ML Operations & Registry controls in `AdminWorkspaces.tsx`.

## 2026-12-06 — Intelligent Document Processing & PaddleOCR Extraction System
- **Architecture & Registry:**
  - Documented the end-to-end PaddleOCR (`3.7.0`) pipeline in `docs/document-intelligence-architecture.md` and registered `driving_licence` in `DOCUMENT_TYPE_REGISTRY` (`backend/app/modules/documents/registry.py`) and `DocumentCategoryLiteral` (`backend/app/modules/documents/schemas.py`).
- **Extraction (`backend/app/modules/documents/extractor.py`):**
  - Added `driving_licence` classification and masked extraction (`driving_licence_number` masked as `****XXXX`, `holder_name`, `issuing_authority`, `vehicle_class`, `date_of_birth`, `issue_date`, `validity_date`), plus expanded `rc_book` (`engine_number` masked, `registered_owner_name`, `vehicle_class`, `registration_date`) and `fir_police_report` (`police_station`, `complainant_name`).
- **APIs (`backend/app/modules/documents/router.py`, `backend/app/modules/staff/router.py`, `backend/app/modules/staff/service.py`):**
  - Added customer-scoped `POST /api/v1/documents/{document_id}/process`, `GET /api/v1/documents/{document_id}/processing-status`, `GET /api/v1/documents/{document_id}/ocr-results`, and `GET /api/v1/documents/{document_id}/extracted-fields`.
  - Added staff review endpoints `GET /api/v1/staff/documents/verification-queue`, `GET /api/v1/staff/documents/{document_id}/review`, and `PATCH /api/v1/staff/documents/{document_id}/fields/{field_id}` (non-destructive review: updates `review_status`, preserves raw `extracted_value`, logs `DocumentCorrectionRequest` + `StaffAuditLog`).
- **Frontend (`StaffSecondaryWorkspaces.tsx`, `staff.ts`):**
  - Built the two-panel Staff Document Verification workspace (Left: document metadata, warnings, redacted OCR text, and correction history; Right: extracted fields with confidence/validation/review badges and inline Accept / Correct / Reject actions).

## 2026-12-06 — Automatic Staff Claim Assignment & Staff/Admin Integration
- **Database Migration (`20261206_0018_staff_claim_assignments.py`):**
  - Added `staff_availability`, `staff_assignments` (with unique current-claim partial index), and `staff_assignment_events`.
- **Backend (`StaffAssignmentService`):**
  - Implemented availability-aware least-loaded automatic assignment (`backend/app/modules/staff/assignment_service.py`), triggered after `ClaimsService.submit_claim` commits (`backend/app/modules/claims/service.py`).
  - Added unassigned queue fallback + supervisor notification, `/api/v1/staff/assignments/*` lifecycle endpoints, `/api/v1/admin/assignments/*` manual assignment & reassignment endpoints, and `/api/v1/motor/claims/{claim_id}/assign`.
- **Frontend:**
  - Integrated **Assigned Claims Queue** into `StaffTasksSection.tsx` and **Claim Assignment Management** into `AdminWorkspaces.tsx` (`/admin/assignments`).

## 2026-12-06 — Motor Insurance Customer Claim Submission Workflow
- **Backend (`/api/v1/motor/claims`):**
  - Added single-call transactional `POST /api/v1/motor/claims`, `GET /api/v1/motor/claims`, and `GET /api/v1/motor/claims/{claim_id}` in `backend/app/modules/claims/router.py` and `ClaimsService.submit_direct_motor_claim` (`backend/app/modules/claims/service.py`) with `Idempotency-Key` deduplication and strict ownership/policy-window validation.
  - Extended `ClaimCircumstancesInput` with optional driver details (`driver_name`, `driver_relationship`, `driving_licence_available`) and `EvidenceCategoryLiteral` with `driving_licence`, `rc_book`, and `policy_document` (`backend/app/modules/claims/schemas.py`).
- **Frontend (`DashboardPage.tsx`, `ClaimWizardPage.tsx`):**
  - Added **Motor Insurance Claims** quick-action card with **"Report a New Claim"** CTA and 6 navigation links (`My Motor Policies`, `My Vehicles`, `Submit a Claim`, `My Claims`, `Claim Documents`, `Claim Status`) on `DashboardPage.tsx`.
  - Enhanced `ClaimWizardPage.tsx` with driver details, additional document categories, section Edit buttons, and explicit non-approval submission confirmation.

## 2026-12-06 — Staff Portal, Admin Portal & Super Admin Governance Implementation
- **Database Migrations (`20261206_0016`, `20261206_0017`):**
  - Added Staff RBAC & Operations tables (`departments`, `designations`, `roles`, `permissions`, `role_permissions`, `staff_profiles`, `staff_invitations`, `staff_tasks`, `staff_task_events`, `staff_internal_notes`, `staff_notifications`, `staff_audit_logs`, `fraud_cases`, `underwriting_decisions`, `staff_copilot_runs`) and Governance tables (`admin_announcements`, `approval_requests`, `configuration_versions`, `feature_flags`, `motor_insurance_products`, `product_versions`, `ai_agent_configs`).
  - Expanded `user_roles` to all 10 roles (`customer`, `claims_officer`, `underwriter`, `document_verifier`, `fraud_investigator`, `customer_support`, `finance_manager`, `operations_supervisor`, `admin`, `super_admin`).
- **Backend APIs (`/api/v1/staff/*`, `/api/v1/admin/*`, `/api/v1/super-admin/*`):**
  - Implemented granular permission enforcement (`require_staff_permissions`), active employment/account status validation, Super Admin privilege escalation protection, maker-checker refund & governance approvals, Motor/Health/Life claims & product governance, PaddleOCR non-destructive field corrections, InsureMate Staff Copilot (`qwen3.5:4b` / `qwen3:4b` / `gemma3:4b`), and emergency access revocation.
- **Frontend Portals:**
  - Implemented `/staff/login`, `/staff/:section`, `/admin/login`, `/admin/:section`, `/super-admin/login`, and `/super-admin/:section` using existing Supabase Auth, `shadcn/ui`, and Tailwind design tokens.

## 2026-12-06 — Full Repository Audit, Bug Fixes, Performance & Documentation Update
- **Security & Backend Integrity:**
  - Added magic-byte (`validate_document_bytes`) and ClamAV (`scan_bytes_clamav`) checks to Health and Life claim document uploads (`backend/app/modules/health/service.py`, `backend/app/modules/life/service.py`).
  - Added `scan_bytes_clamav` malware screening to motor claim evidence completion (`backend/app/modules/claims/service.py`).
  - Hardened `PaymentsService` against naive/aware `datetime` comparison errors (`_as_utc`), concurrent `verify_payment` `IntegrityError` races, and concurrent `processing` refund over-approvals (`sum_committed_refunds_for_payment`).
  - Added IP-based sliding-window rate limiting to `/api/v1/health/assistant/chat` and `/api/v1/life/assistant/chat`.
  - Fixed ML feature builder (`backend/app/modules/intelligence/features.py`) to preserve `policy_deductible_paise=0` instead of defaulting to ₹1,000.
  - Masked vehicle `registration_number` in InsureMate's `get_my_vehicles` tool context (`backend/app/modules/assistant/tool_registry.py`).
  - Added regression tests in `backend/tests/test_audit_fixes.py`.
- **Frontend Reliability, Accessibility & Performance:**
  - Added `frontend/src/components/ErrorBoundary.tsx` wrapping `AppRoutes` in `frontend/src/App.tsx`.
  - Added missing `Health Insurance` navigation link to the mobile drawer in `frontend/src/components/PublicHeader.tsx`.
  - Removed `motion/react` from `frontend/src/pages/DashboardPage.tsx`, reducing the `DashboardPage` production bundle chunk from `170.72 kB` (`56.27 kB` gzip) to `24.32 kB` (`6.66 kB` gzip).
  - Eliminated React `act(...)` warnings in `frontend/src/test/payments.test.tsx`.
- **Deployment & Documentation:**
  - Updated `vercel.json` (`"framework": null`, `?__vercel_path=/api/$1`) and `api/index.py` (`_VercelRewritePathMiddleware`) to resolve Vercel FastAPI catch-all and rewrite path-loss 404s locally (pending push & Vercel Dashboard check).
  - Updated `backend/.env.example` (removed hardcoded project ref, added Phase 5–9/Turnstile/Gemini vars) and added root `README.md`, `.env.example`, `docs/bug-report.md`, `docs/testing.md`, and `docs/changelog.md`.
