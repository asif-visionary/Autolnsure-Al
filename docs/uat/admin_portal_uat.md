# Admin Portal UAT — AutoInsure AI

- **Scope:** `UAT-ADM-01` through `UAT-ADM-03` covering `/admin/login`, `/admin`, `/super-admin`, staff/department management, operational exceptions & escalations, SLA monitoring & bottlenecks, report exports, and audit logs.
- **Key Acceptance Rules:**
  - Dashboard counts match authoritative database records without duplicate inflation.
  - Admin cannot grant themselves `super_admin` or unrestricted financial settlement approval authority.
  - Audit logs remain append-only and uneditable by ordinary users.
- **Human UAT Execution Status:** `READY_FOR_TEST` (awaiting Staging deployment & Admin Representative tester).
