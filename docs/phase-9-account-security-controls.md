# Phase 9 — Account Security Controls

## Integrated Controls
- Reuses Supabase Auth TOTP MFA, OAuth/identity linking, and `POST /api/v1/auth/logout-all` (`sessions_revoked_after` cutoff) in `identity/router.py` and `SecuritySettingsPage.tsx` (`/settings/security`).
- `CustomerHeader` provides direct links to both `Security & MFA` (`/settings/security`) and `Privacy & Data` (`/privacy`).
- Account deletion submissions (`POST /api/v1/customer/privacy/deletion-request`) log `account_deletion_requested` / `account_deletion_cancelled` events to `auth_audit_events` and revoke active sessions when entering `deletion_pending`.
