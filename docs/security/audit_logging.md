# Audit Logging & Security Monitoring — AutoInsure AI

- **Trusted Backend Audit Trails:** Authentication events (`auth_audit_events`), staff actions (`staff_audit_logs`), financial approvals/reconciliation (`finance_audit_events`), operational exceptions (`operational_exception_events`), and system notifications (`system_notification_audit_logs`) are recorded server-side with actor ID, role, resource ID, timestamp, outcome, and `X-Request-ID`.
- **Append-Only & Client Isolation:** Audit tables revoke `PUBLIC`, `anon`, and `authenticated` write privileges and are protected by RLS (`deny_direct_client_access_*` for internal audit tables; `internal.%` filtered from customer security activity).
- **Log Redaction:** `backend/app/core/logging.py` recursively redacts sensitive keys and hashes client IPs (`hash_ip`) using `IP_HASH_SALT`.
