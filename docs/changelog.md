# AutoInsure AI — Audit & Hardening Changelog

## 2026-12-07 — Admin Staff, Department, Role & Workload Management
- **Backend Workforce Service & APIs ([workforce_schemas.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/workforce_schemas.py), [workforce_service.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/workforce_service.py), [router.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/router.py)):**
  - Added `/api/v1/admin/staff` (directory with search/filters/pagination), `/admin/staff/{staff_id}` (profile, permissions, audit history), `PATCH /admin/staff/{staff_id}` (profile & department transfer), `PATCH /admin/staff/{staff_id}/role` (blocking self-role modification and Admin->Super Admin escalation), `PATCH /admin/staff/{staff_id}/availability`, `PATCH /admin/staff/{staff_id}/capacity`, `/admin/departments/{department_id}` (blocking deactivation when active work exists), `/admin/departments/{department_id}/members`, `/admin/permissions`, and `/admin/workload/*` (`overview`, `departments`, `unassigned`).
- **Frontend ([AdminWorkforceWorkspace.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/admin/AdminWorkforceWorkspace.tsx), [AdminLayout.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/admin/AdminLayout.tsx), [AdminPortalPage.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/pages/AdminPortalPage.tsx)):**
  - Added unified Staff Directory, Staff Detail Modal (profile, audited role assignment, availability, max capacity, effective permissions), Department Workloads, and Unassigned Work Queue on `/admin/staff` and `/admin/workload`.

## 2026-12-07 — Admin Operational Exceptions Management & Escalation
- **Database Migration (`20261206_0023_operational_exceptions_and_escalation.py`):**
  - Added `operational_exception_rules`, `operational_exceptions`, `operational_exception_assignments`, `operational_exception_escalations`, and `operational_exception_events`.
- **Backend Detection, Lifecycle & APIs ([exceptions_models.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/exceptions_models.py), [exceptions_service.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/exceptions_service.py), [router.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/router.py), [rbac.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/staff/rbac.py)):**
  - Added 11 `exceptions.*` RBAC permissions (`exceptions.read`, `create`, `assign`, `reassign`, `escalate`, `resolve`, `close`, `reopen`, `rules.read`, `rules.manage`, `history.read`).
  - Implemented `OperationalExceptionsService` with idempotent rule-driven detection across Motor, Health, and Life claims (`UNASSIGNED_CLAIM`, `WORKFLOW_STALLED` excluding paused customer-info claims, `DOCUMENT_OCR_FAILURE`, `AI_PROCESSING_FAILURE`), optimistic-locked assignment/reassignment preserving historical assignments, level 1–3 escalation (blocking Super Admin for non-integration exceptions), strict state transitions, immutable `OperationalExceptionEvent` + `StaffAuditLog` auditing, and `StaffNotification` alerts.
  - Added `/api/v1/admin/exceptions*` and `/api/v1/staff/exceptions*` endpoints.
- **Frontend ([AdminExceptionsWorkspace.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/admin/AdminExceptionsWorkspace.tsx), [AdminLayout.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/admin/AdminLayout.tsx), [AdminPortalPage.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/pages/AdminPortalPage.tsx), [StaffClaimWorkflowPages.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/staff/StaffClaimWorkflowPages.tsx)):**
  - Added Admin `/admin/exceptions` workspace (8 KPI cards, distributions, filterable queue, detail/assign/escalate/resolve/close/reopen modal, SLA rule toggles) and `StaffAssignedExceptionsPanel` in Staff Portal `My Tasks`.

## 2026-12-06 — Staff Portal Navigation Audit & Unique Route Architecture
- **Root Cause Fixed:** `ROLE_NAV_MENUS.claims_officer` previously pointed all 13 claim/document/AI/decision/history items to `/claims/dashboard?section=...` while `StaffDashboardPage.tsx` ignored `?section=`, and `App.tsx` lacked nested `/staff/claims/*` and `/staff/documents/verification` routes.
- **Unique Route Map & Sidebar ([navigation.ts](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/lib/navigation.ts), [App.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/App.tsx), [StaffLayout.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/staff/StaffLayout.tsx)):**
  - Configured unique routes for all 13 Staff Portal items plus `/staff/claims/:claimId` dynamic claim detail with `?from=` back-navigation, collapsible parent-child submenus, auto-expansion on active child routes, exact `aria-current="page"` highlighting, and breadcrumbs.
- **Dedicated Pages ([StaffClaimWorkflowPages.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/staff/StaffClaimWorkflowPages.tsx), [StaffPortalPage.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/pages/StaffPortalPage.tsx)):**
  - Implemented `AssignedClaimsPage`, `NewClaimsPage`, `InReviewClaimsPage`, `PendingInformationPage`, `CompletedClaimsPage`, `AIClaimAssessmentPage`, `ClaimAmountPredictionPage`, `DamageAssessmentPage`, `EstimationExplanationPage`, `ClaimDecisionQueuePage`, `ClaimHistoryPage`, and `StaffClaimDetailPage` backed by `/api/v1/staff/*` and `/api/v1/motor/*` APIs and `SECTION_PERMISSIONS` RBAC enforcement.

## 2026-12-06 — Admin Operations Monitoring & Claim Reporting
- **Backend Reporting Service & APIs ([reporting_service.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/reporting_service.py), [reporting_schemas.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/reporting_schemas.py), [router.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/admin/router.py)):**
  - Implemented `AdminReportingService` querying authoritative Motor (`Claim`), Health (`HealthInsuranceClaim`), and Life (`LifeInsuranceClaim`) claim records (excluding drafts, keyed by `claim_id` to prevent double-counting across events, assessments, or assignments).
  - Added `/api/v1/admin/reports/overview`, `/claims`, `/status-distribution`, `/submission-trends`, `/pending`, `/decisions`, `/settlements`, and `/claims/export` gated by `require_staff_permissions("admin.staff.manage", "reports.read")`.
  - Added spreadsheet formula-injection sanitization (`'` prefixing `=`, `+`, `-`, `@`, `\t`, `\r`) and `StaffAuditLog` (`admin.reports.claims_exported`) on CSV exports.
- **Frontend ([AdminReportsWorkspace.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/admin/AdminReportsWorkspace.tsx), [AdminPortalPage.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/pages/AdminPortalPage.tsx)):**
  - Replaced the placeholder analytics view on `/admin/analytics` with `AdminReportsWorkspace` featuring KPI drill-down cards, cross-line category breakdown, status distribution bars, daily/weekly/monthly submission trends, operational attention queue, server-paginated All Claims table with lifecycle inspection modal, Decisions & Settlements tabs, CSV export, and 15s visibility-aware refresh.

## 2026-12-06 — Customer Claim Tracking & Verified Status Timeline
- **Central Status Mapping ([status_mappings.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/dashboard/status_mappings.py)):**
  - Added `CUSTOMER_STATUS_DISPLAY` and `get_customer_status_display` mapping every canonical internal/customer state to safe customer-facing labels and descriptions, keeping internal fraud/ML states projected to `"Claim Under Review"`.
- **Backend Tracking Service & APIs ([tracking_service.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/claims/tracking_service.py), [router.py](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/backend/app/modules/claims/router.py)):**
  - Added `GET /api/v1/customer/claims/{claim_id}/tracking` and `GET /api/v1/customer/claims/{claim_id}/tracking/history` enforcing strict `customer_id` ownership (`404` on unauthorized), filtering to `is_customer_visible=True` events, and gating `approved` / `rejected` / `settled` projections behind verified decision/settlement records.
  - Integrated deduplicated customer-visible `ClaimEvent` publication into `MotorClaimDecisionService`.
- **Frontend ([ClaimTrackingCard.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/components/claims/ClaimTrackingCard.tsx), [ClaimDetailPage.tsx](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/frontend/src/pages/ClaimDetailPage.tsx)):**
  - Added visibility-aware live status polling (`15s` when active & online), manual refresh, offline/stale-data alerts, monotonic `last_verified_at` guard, action-required banners, separated decision vs settlement cards, and chronological verified status timeline.

## 2026-12-06 — Authorised Motor Claim Decision & Audit Management System
- **Database Migration (`20261206_0022_motor_claim_decisions_and_audit.py`):**
  - Added `motor_claim_decisions`, `motor_claim_decision_evidence`, `motor_claim_decision_events`, `motor_claim_decision_approvals`, and `insurer_decision_records` with PostgreSQL RLS.
- **Backend (`backend/app/modules/motor/decisions/`):**
  - Implemented `MotorClaimDecisionService` enforcing `claims.decide` RBAC, `claims_authority_limit_paise` checks, maker-checker separation of duties (`> ₹50,000`), `REJECT` policy-clause validation, `REFER_TO_INSURER` external record creation, `409` immutability on submitted decisions, versioning, and append-only `MotorClaimDecisionEvent` + `StaffAuditLog` auditing.
  - Added `/api/v1/staff/motor/decisions*`, `/api/v1/staff/motor/claims/{claim_id}/decision-review`, `/api/v1/motor/claims/{claim_id}/decision-history`, `/api/v1/motor/decisions/{decision_id}`, and `/api/v1/admin/motor/claims/{claim_id}/insurer-decision`.
- **Frontend (`AuthorisedClaimDecisionsPanel.tsx`, `StaffClaimsSection.tsx`):**
  - Built the **Authorised Claim Decisions** queue, metrics, authority-limit display, structured decision form, and append-only audit event history inside `StaffClaimsSection.tsx`.

## 2026-12-06 — Motor Insurance Claims Officer Assessment System
- **Database Migration (`20261206_0021_motor_claim_officer_assessments.py`):**
  - Added `motor_claim_assessments`, `motor_claim_assessment_reviews`, `motor_claim_assessment_evidence`, `motor_claim_assessment_events`, and `motor_claim_assessment_amendments` with PostgreSQL RLS.
- **Backend (`backend/app/modules/motor/assessments/`):**
  - Implemented `MotorClaimAssessmentService` enforcing claim assignment ownership, policy validity checks, non-mutating OCR/ML/Fraud aggregation, draft saving, explicit-confirmation submission, `409` immutability on submitted assessments, formal amendments, supervisor return-for-revision, `StaffNotification` alerts, and `StaffAuditLog` auditing.
  - Added `/api/v1/staff/motor/claims/{claim_id}/assessment*`, `/api/v1/staff/motor/assessments/*`, and `/api/v1/admin/motor/assessments*`.
- **Frontend (`MotorClaimAssessmentWorkspace.tsx`, `StaffClaimsSection.tsx`, `AdminWorkspaces.tsx`):**
  - Built the Claims Officer Structured Assessment Workspace (Policy & Fraud, Financials, Assessment Form, History) and Admin Motor Claim Assessments Oversight card.

## 2026-12-06 — Fraud Analyst Investigation & Review System
- **Database Migration (`20261206_0020_fraud_investigations_and_notes.py`):**
  - Added `motor_fraud_investigations`, `fraud_investigation_notes`, `fraud_investigation_evidence`, `fraud_investigation_events`, and `fraud_investigation_outcomes` with PostgreSQL RLS.
- **Backend (`backend/app/modules/fraud/`):**
  - Implemented `FraudInvestigationService` with automatic case creation from `HIGH`/`CRITICAL` ML fraud assessments and Claims Officer escalations, least-loaded active `fraud_investigator` assignment (with `UNASSIGNED` supervisor fallback), controlled status transitions, immutable submitted notes with addendum support, draft editing, evidence references, and optional AI draft assistance (`assistant.py`).
  - Added `/api/v1/staff/fraud/investigations/*`, `/api/v1/staff/fraud/drafts/*`, `/api/v1/staff/fraud/notes/*`, and `/api/v1/admin/fraud/investigations/*`.
- **Frontend (`FraudInvestigationWorkspace.tsx`, `StaffSecondaryWorkspaces.tsx`, `AdminWorkspaces.tsx`):**
  - Built the **Fraud Investigation** dashboard metrics, filtered queue, investigation details workspace (claim info, ML fraud indicators, prediction/reserve, supporting documents), structured Investigation Notes Editor (Save Draft, Submit Note, Add Addendum, AI Draft Assistance), and Admin Fraud Investigation Oversight card.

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
