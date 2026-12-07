# Security Hardening, Observability & Backup Strategy

## 1. Security Controls Implemented
- **Container Hardening:** `backend/Dockerfile` runs as non-root `appuser`; `.dockerignore` excludes `.env*`, `.venv/`, `.pytest_cache/`, and local storage. `frontend/Dockerfile` serves static assets via Nginx with `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `X-Frame-Options: SAMEORIGIN`.
- **API Security (`backend/app/main.py`):**
  - Swagger `/api/docs` disabled when `APP_ENV=production`; `redoc_url=None`.
  - `/api/v1/*` responses include `Cache-Control: no-store, private`, `X-Content-Type-Options: nosniff`, and `X-Request-ID`.
  - Unhandled exceptions log `err_type` + `request_id` without leaking stack traces or secrets.

## 2. Health, Logging & Alerting
- **Liveness:** `GET /api/v1/health/live` -> `200 {"status": "ok"}`.
- **Readiness:** `GET /api/v1/health/ready` -> `200` on DB connectivity, `503` if DB is unavailable.
- **Dependency Health:** `GET /api/v1/health/deps` -> reports `database`, `auth`, `storage`, `payment_gateway`, `ai_provider`, `email_provider` without exposing credentials.

## 3. Backup, Recovery, RPO & RTO
- **Database Backups:** Managed by Supabase PostgreSQL in hosted environments.
- **RPO / RTO:** **`NOT_DEFINED` / `NOT_VERIFIED`** until live Staging/Production Supabase Pro PITR is provisioned and an isolated restore drill is executed.
