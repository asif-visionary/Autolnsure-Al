# Phase 9 — Account Security Controls

- Reuses Phase 1 Supabase Auth TOTP MFA, OAuth/identity linking, and `POST /api/v1/auth/logout-all` (`sessions_revoked_after`) in `backend/app/modules/identity/router.py` and `frontend/src/pages/SecuritySettingsPage.tsx`.
- Account deletion requests and cancellations log `account_deletion_requested` and `account_deletion_cancelled` events to `auth_audit_events`.
- `CustomerHeader.tsx` links directly to both `/settings/security` (`Security & MFA`) and `/privacy` (`Privacy & Data`).
