# Staff Portal Integration Plan — AutoInsure AI

**Date:** 2026-12-06  
**Scope:** Multi-Insurance Operations Staff Portal (Motor, Health, Life)

---

## 1. Phase 0 Inspection Summary

### Existing Reusable Components
- **Auth & Security:** Supabase Auth (`AuthContext.tsx`, `LoginPage.tsx`, `MfaChallengePage.tsx`), FastAPI JWKS JWT verification (`backend/app/core/security.py`), `sessions_revoked_after`, `require_roles`, `require_aal2`, `InMemorySlidingWindowLimiter`.
- **Database & Migrations:** SQLAlchemy 2.x async + Alembic (`20261130_0001` through `20261201_0015`). Existing tables: `customer_profiles`, `user_roles`, `vehicles`, `policies`, `claims`, `claim_events`, `claim_decisions`, `documents`, `document_extractions`, `document_corrections`, `claim_predictions`, `claim_model_versions`, `payment_orders`, `payments`, `refunds`, `support_tickets`, `grievances`, `notifications`, `health_*`, `life_*`.
- **AI / OCR / ML:** `PaddleOCRProvider` (`paddleocr 3.7.0`), `OllamaProvider` (`httpx` REST), `GoogleGenAIProvider`, `IsolationForest` + rule-based fraud scoring in `staff/service.py`, `XGBRegressor` claim predictor.
- **Frontend UI:** React 18, TypeScript, Tailwind CSS, `shadcn/ui` primitives (`Button`, `Card`, `Badge`, `Alert`, `Input`, `Label`, `Select`, `Tabs`, `Dialog`, `Separator`), `AppShell.tsx`, `apiRequest` (`src/lib/api.ts`), `formatPaiseINR` (`src/lib/formatters.ts`).

### Baseline Status
- **Frontend:** `23` test files, `86` tests passing (`vitest run`).
- **Backend:** `203` passed, `2` skipped, `2` pre-existing failures (`test_health_insurance.py:184`, `test_life_insurance.py:242`).
- **Uncommitted Changes:** Protected in `api/index.py`, `assistant/tool_registry.py`, `claims/service.py`, `health/*`, `life/*`, `payments/service.py`, `App.tsx`, `DashboardPage.tsx`, etc.

---

## 2. Target Architecture & Integration Sequence

1. **Staff Auth & RBAC (`user_roles` + `staff_profiles` + `roles`/`permissions`/`role_permissions` + `staff_invitations`):**
   - Support all 9 staff roles (`claims_officer`, `underwriter`, `document_verifier`, `fraud_investigator`, `customer_support`, `finance_manager`, `operations_supervisor`, `admin`, `super_admin`) with backward compatibility for existing role names.
   - Dedicated `/staff/login` route; no public staff registration; admin-only staff invitation & provisioning; employment/account status validation; MFA (`aal2`) enforcement for privileged roles.
2. **Database Migration (`20261206_0016_staff_portal_rbac_and_operations.py`):**
   - Add `departments`, `designations`, `roles`, `permissions`, `role_permissions`, `staff_profiles`, `staff_invitations`, `staff_tasks`, `staff_task_events`, `staff_internal_notes`, `staff_notifications`, `staff_audit_logs`, `fraud_cases`, `underwriting_decisions`, `staff_copilot_runs`.
   - Extend `user_roles` check constraint cleanly while keeping existing data valid.
3. **Backend APIs (`/api/v1/staff/*`):**
   - Modularize `backend/app/modules/staff/` into `models.py`, `rbac.py`, `schemas.py`, `service.py`, `copilot.py`, `router.py`.
   - Enforce server-side permission checks (`require_permissions(...)`), department scoping, ownership checks on tasks/tickets, maker-checker on refunds, and immutable audit logging.
4. **InsureMate AI Staff Copilot:**
   - State-graph orchestrator with domain assistants (`claims`, `document`, `motor`, `health`, `life`, `fraud`), `qwen3.5:4b` & `qwen3:4b` model selection/comparison via `OllamaProvider` (with deterministic fallback when Ollama is offline), narrow typed read-only tools, human-approval controls, and PII-scrubbed audit logging.
5. **Frontend Staff Portal (`/staff/*` + existing role dashboard routes):**
   - Permission-aware collapsible sidebar, compact top bar with global search, notifications, help, profile, role/department badge, and logout.
   - Functional workspaces for Overview, My Tasks, Applications & Underwriting, Claims Management (Motor/Health/Life), Document Verification (PaddleOCR), Fraud & Risk, AI Copilot, Customers & Support, Finance (Maker-Checker), Operations Supervisor & Reports, Notifications, My Profile, and Admin Staff Provisioning.
   - Full 10 UI states and responsive/accessible layouts.
6. **Testing & Verification:**
   - Comprehensive backend `pytest` suite covering all 17 test scenarios in Phase 15 + `ruff` + `mypy`.
   - Frontend `vitest` suite + `tsc --noEmit` + `vite build` + customer regression check.
