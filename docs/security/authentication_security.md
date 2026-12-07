# Authentication Security — AutoInsure AI

- **Provider:** Supabase Auth with asymmetric JWT verification (`RS256` / `ES256` via JWKS) in `backend/app/core/security.py`. `HS256` and `none` algorithms are rejected.
- **Session & Revocation:** Every authenticated request validates `exp`, `nbf`, `iss`, `aud = authenticated`, UUID `sub`, `account_status == 'active'`, and `claims.iat > profile.sessions_revoked_after`.
- **Registration & Role Integrity:** `/api/v1/auth/session-sync` ignores client-supplied roles and assigns `user_roles.role = 'customer'` by default. Staff/Admin onboarding uses dedicated backend invitation workflows.
- **MFA Enforcement:** `require_aal2` protects sensitive actions such as `POST /api/v1/admin/users/{user_id}/role`. `get_current_staff_principal` enforces `aal2` when `mfa_enrolled=True`, `staff_profile.mfa_required=True`, or when the user holds a role in `PRIVILEGED_MFA_ROLES` (`fraud_investigator`, `finance_manager`, `operations_supervisor`, `admin`, `super_admin`) in `staging`/`production`.
