# Admin & Super Admin Architecture — AutoInsure AI

**Date:** 2026-12-06  
**Status:** Implementation Phase

---

## 1. Existing Project Reuse Assessment

| Layer | Reused Components | New / Extended Components |
| :--- | :--- | :--- |
| **Auth & Identity** | Supabase Auth (`AuthContext.tsx`), `verify_jwt_claims`, `get_current_principal`, `user_roles`, `sessions_revoked_after` | `/admin/login`, `/super-admin/login`, `super_admin` privilege guard |
| **RBAC & Staff** | `staff_profiles`, `departments`, `designations`, `roles`, `permissions`, `role_permissions`, `staff_invitations`, `staff_audit_logs` | Expanded permission categories, Admin-only vs Super-Admin-only enforcement |
| **Insurance Domains** | `policies`, `claims`, `health_insurance_products`, `life_insurance_products`, `documents`, `payments`, `refunds` | `motor_insurance_products`, `product_versions`, `approval_requests` |
| **AI & Operations** | `OllamaProvider`, `StaffCopilotRun`, `PaddleOCRProvider` | `ai_agent_configs`, AI health & latency monitoring endpoints |
| **Governance** | `StaffAuditLog`, `AuthAuditEvent` | `admin_announcements`, `configuration_versions`, `feature_flags` |

---

## 2. Architecture & Trust Boundaries

1. **Single Identity Infrastructure:** `/login`, `/staff/login`, `/admin/login`, and `/super-admin/login` all authenticate via Supabase Auth and synchronize via `POST /api/v1/auth/session-sync`.
2. **Server-Authoritative Authorization:** Frontend route guards are UX conveniences only. Every `/api/v1/admin/*` and `/api/v1/super-admin/*` endpoint independently verifies JWT signature, active `account_status`/`employment_status`, MFA (`aal2` when enrolled or required), and granular permissions.
3. **Privilege Separation:**
   - Ordinary `admin` users **cannot** create, promote, suspend, or revoke `super_admin` accounts, nor grant `super_admin.*` permissions.
   - `super_admin` accounts require explicit MFA (`aal2` in production/when enrolled) and cannot access sensitive customer medical/identity documents without audited purpose-based workflows.
4. **Maker-Checker Governance:** Refunds, privileged permission grants, product publication, and critical configuration changes support explicit approval workflows (`approval_requests`).
5. **Append-Only Audit Trail:** `staff_audit_logs` has zero update/delete APIs.
