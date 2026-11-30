# ADR-002: Authentication Provider

**Status:** Accepted (Phase 0)  
**Date:** 2026-11-30  
**Module Scope:** M01 (Authentication & Onboarding), Cross-Platform Identity  

---

## Context
AutoInsure AI must support email/password login, email verification, password reset, magic links, Google OAuth, GitHub OAuth, optional Microsoft OAuth, TOTP MFA, session revocation, and Mobile OTP verification, while guaranteeing that public users can never self-assign staff or administrator roles.

## Options Considered
1. **Supabase Auth (managed identity) + FastAPI local JWT verification & PostgreSQL `user_roles`**
2. **Custom FastAPI JWT + OAuth2 implementation from scratch**
3. **Auth0 / Clerk**

## Decision
Use **Supabase Auth** for credential management, OAuth 2.0 PKCE flows (Google, GitHub, optional Microsoft), magic links, password resets, and TOTP MFA, paired with **FastAPI backend JWT validation** and authoritative **PostgreSQL `user_roles` & `customers` tables**.

## Reasons
- Eliminates risky custom password hashing, OAuth state/PKCE handling, and TOTP secret lifecycle code.
- Generous Free Tier (50,000 MAUs, social OAuth, and TOTP MFA included) lowers Phase 1 startup cost while remaining portable via standard JWTs.
- Decoupling business roles (`user_roles`) in PostgreSQL ensures JWT metadata alone cannot be tampered with or misconfigured to elevate privileges.

## Trade-Offs
- **Free Tier Inactivity Pause:** Supabase Free projects pause after 7 days of inactivity — **Pro plan is mandatory for staging/production**.
- **SMS MFA Limitation:** Phone/SMS MFA is not included in Supabase Free Tier; Mobile OTP verification requires an Indian TRAI DLT-registered SMS gateway (e.g., MSG91/Twilio) integrated via backend.
- **Session Granularity:** Revoking "all sessions" across devices requires tracking a server-side `sessions_revoked_after` timestamp in Redis/PostgreSQL in addition to calling Supabase sign-out APIs, since short-lived JWTs are otherwise stateless until expiry.

## Security Considerations
- Backend verifies JWT signature, `exp`, `iss`, `aud`, and `sessions_revoked_after` on every protected endpoint.
- Automatic account linking across OAuth providers with the same email is disabled unless `email_verified = true` AND explicit verification policy passes.
- Public signup triggers upsert `user_roles.role = 'customer'` unconditionally.

## Consequences
- FastAPI must maintain a `/api/v1/auth/session-sync` endpoint and JWT verification middleware.
- Production deployment checklist requires Supabase Pro + custom SMTP + DLT SMS integration.
