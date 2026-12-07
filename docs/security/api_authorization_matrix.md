# API Authorization Matrix — AutoInsure AI

- **Customer Endpoints (`/api/v1/customer/*`, `/api/v1/vehicles/*`, `/api/v1/policies/*`, `/api/v1/payments/*`, `/api/v1/assistant/*`):** Enforce `require_roles("customer")` (plus `require_verified_email` / `require_completed_onboarding` where applicable) and `customer_id == principal.user_id` ownership checks returning `404` on mismatch.
- **Staff, Finance, Admin & Super Admin Endpoints (`/api/v1/staff/*`, `/api/v1/finance/*`, `/api/v1/admin/*`, `/api/v1/super-admin/*`):** Enforce `get_current_staff_principal` / `require_staff_permissions(...)`, active `employment_status`, and AAL2 MFA on `PRIVILEGED_MFA_ROLES` in `staging`/`production`.
- **Internal Service Endpoints (`/api/v1/internal/*`):** Require `X-Internal-Service-Token` verified with `hmac.compare_digest`.
- **Webhooks (`/api/v1/webhooks/*`):** Verify `HMAC-SHA256` over raw request bytes (`razorpay`, `payouts`, `services/{provider}`, `insurance/claims/{provider}`, `notifications/{provider_name}`) with IP rate limiting and idempotent event deduplication.
- **Public Catalog & Health Endpoints:** `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health/deps`, `/api/v1/health/products`, `/api/v1/life/products`, `/api/v1/pincodes/{pincode}` expose no customer PII or secrets.
