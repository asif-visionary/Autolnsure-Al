# AutoInsure AI — Security Architecture

---

## 1. Authentication & Authorization
- **Identity Provider:** Supabase Auth with server-side JWKS JWT verification (`backend/app/core/security.py`).
- **RBAC:** Server-enforced roles stored in `user_roles` (`customer`, `claims_officer`, `investigator`, `underwriter`, `admin`) via `require_roles(...)`. Public registration forces `role = 'customer'`.
- **Ownership & RLS:** Every customer endpoint scopes queries to `customer_id == current_customer.id` AND PostgreSQL Row Level Security runs under least-privilege `autoinsure_app`.

## 2. Data, File & Payment Security
- **Transport & Headers:** HSTS, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` (`vercel.json` + FastAPI middleware).
- **Payments:** Server-computed `amount_paise`, Razorpay API verification, and HMAC-SHA256 webhook signature checks over raw request bytes (`payments/`).
- **Files:** Private storage buckets (`customer-avatars`, `customer-documents`), short-lived signed URLs (`<= 300s`), SHA-256 checksums, and ClamAV integration hook.
- **Audit & Privacy:** Immutable `audit_logs`, `health_audit_logs`, `life_audit_logs`; DPDP Act consent tracking (`customer_consents`).

## 3. Security Limitations & Required External Reviews
- Live ClamAV daemon, live Supabase production RLS verification, DAST/penetration testing, and formal DPDP/IRDAI compliance sign-off are required before production launch.
