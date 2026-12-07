# Security Event Monitoring — AutoInsure AI

- **Tracked Signals:**
  - `401` authentication failures & invalid/expired JWTs (`http_security_response` + `auth_401_count`)
  - `403` RBAC/ownership denials (`authz_403_count`)
  - `429` rate-limit triggers (`rate_limit_429_count`)
  - Webhook HMAC verification failures (`webhook_failure_count`)
  - Persistent audit logs (`auth_audit_events`, `staff_audit_logs`, `finance_audit_events`)
- **Incident Escalation:** Correlated anomalies are triaged by `super_admin` / security responders via `POST /api/v1/super-admin/security/incidents` and `PATCH /api/v1/super-admin/security/incidents/{id}` (`DETECTED` -> `ACKNOWLEDGED` -> `INVESTIGATING` -> `CONTAINED` -> `RESOLVED` -> `CLOSED`).
