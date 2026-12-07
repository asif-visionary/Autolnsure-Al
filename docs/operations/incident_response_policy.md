# Incident Response Policy — AutoInsure AI

- **Lifecycle States (`super_admin_security_incidents` / `super_admin_platform_alerts`):**
  - Security Incidents: `DETECTED` -> `ACKNOWLEDGED` -> `INVESTIGATING` -> `CONTAINED` -> `RESOLVED` -> `CLOSED`
  - Platform Alerts: `OPEN` -> `ACKNOWLEDGED` -> `INVESTIGATING` -> `RESOLVED` -> `CLOSED`
- **Roles:** Incident Commander (`super_admin`), Technical Responder, Security Responder, Database/Infrastructure Owner, Finance Owner, Communications Owner.
- **Rules:** Never mark an incident resolved before validating service restoration; preserve original audit logs and evidence (`staff_audit_logs`, `auth_audit_events`).
