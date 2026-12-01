# Backup & Disaster Recovery Procedure

- **Database:** Managed Supabase PostgreSQL automated daily backups (with Point-in-Time Recovery on Pro+ plans).
- **Target Objectives (Plan-Dependent):** Target RPO `<= 24 hours` (daily backup) or `<= 5 minutes` (PITR); Target RTO `<= 2 hours`.
- **Non-DB Dependencies (Must Be Backed Up Independently):**
  - Supabase Storage objects (`customer-avatars`, `customer-documents`)
  - Environment secrets (Supabase, Razorpay, Brevo, Turnstile)
  - OAuth provider settings (Google Cloud, GitHub) and webhook endpoints
- **Verification Status:** **Designed / Pending Live Restore Test** — An isolated backup restoration drill against a separate Supabase/PostgreSQL instance has not yet been executed in this environment.
