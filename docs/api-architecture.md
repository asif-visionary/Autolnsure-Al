# AutoInsure AI — API Architecture

**Framework:** FastAPI (`/api/v1` prefix)  
**OpenAPI Docs:** `/api/docs` (disabled when `APP_ENV=production`)  
**Security Headers:** `X-Request-ID`, `Cache-Control: no-store, private`, `X-Content-Type-Options: nosniff` on all `/api/v1/` responses.

---

## 1. Implemented API Namespaces

| Namespace | Router Module | Auth / Role | Status |
|---|---|---|---|
| `/api/v1/health/live`, `/api/v1/health/ready` | `app.main` | Public | Existing and verified |
| `/api/v1/auth`, `/api/v1/customers`, `/api/v1/dashboard` | `identity`, `customers`, `dashboard` | Authenticated Customer | Existing and verified |
| `/api/v1/vehicles`, `/api/v1/policies`, `/api/v1/claims`, `/api/v1/intelligence` | `vehicles`, `policies`, `claims`, `intelligence` | Customer / Staff ML | Existing and verified |
| `/api/v1/documents`, `/api/v1/payments`, `/api/v1/services`, `/api/v1/location` | `documents`, `payments`, `services`, `location` | Customer / Public Geo | Existing and verified |
| `/api/v1/health/*`, `/api/v1/admin/health/*` | `health` | Public Catalogue / Customer / `admin` | Existing and verified |
| `/api/v1/life/*`, `/api/v1/admin/life/*` | `life` | Public Catalogue / Customer / `admin` | Implemented in this task |
| `/api/v1/assistant/*` | `assistant` | Customer / Authenticated | Existing and verified |
| `/api/v1/staff/*` | `staff` | `claims_officer`, `investigator`, `underwriter`, `admin` | Existing and verified |

---

## 2. Standard Request, Error & Idempotency Contracts
- **Validation:** Strict Pydantic v2 schemas (`ConfigDict(extra="forbid")` on mutation payloads); validation errors normalized via `validation_exception_handler`.
- **Error Envelope:** Normalized `AppError` / `HTTPException` responses with `request_id` correlation and zero internal stack-trace leakage.
- **Idempotency:** Payment orders, Motor policy issuance, Health applications (`/health/policies/apply`), and Life applications (`/life/applications`) require or support `Idempotency-Key` headers.
- **Cross-Customer Protection:** Unauthorized or non-owned resource IDs return `404` to prevent resource enumeration.
