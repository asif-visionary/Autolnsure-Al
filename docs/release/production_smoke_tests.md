# Production Smoke Tests — AutoInsure AI

To be executed immediately after Production deployment using authorised non-destructive test accounts (zero real payments, zero unapproved customer messages):

1. **Frontend:** HTTPS load, asset integrity, auth redirect, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
2. **Backend:** `GET /api/v1/health/live` (`200`), `GET /api/v1/health/ready` (`200`), `GET /api/v1/health/deps` (`200`).
3. **Auth & Isolation:** Unauthenticated `/api/v1/auth/me` -> `401`; privileged role without AAL2 -> `403 MFA_REQUIRED`; cross-customer claim/doc access -> `404`.
4. **Portals & Integrations:** Authorised login for Customer, Staff, Admin, Finance; read-only dashboard & reconciliation checks; private document signed-URL expiry (`<= 300s`).
5. **Status:** `NOT_EXECUTED` (awaiting Production deployment).
