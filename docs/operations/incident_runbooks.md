# Incident Response Runbooks — AutoInsure AI

1. **Application Outage:** Check `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health/deps`, and `GET /api/v1/super-admin/monitoring/metrics`; correlate `X-Request-ID` / `X-Trace-ID` in JSON logs; enable maintenance window if needed; roll back deployment.
2. **Database Degradation:** Verify `/api/v1/health/ready`, inspect pool exhaustion/locks, do not run destructive SQL without approval, coordinate PITR/restore if required.
3. **Security / Account Compromise:** Review `auth_audit_events` and `staff_audit_logs`, trigger `POST /api/v1/auth/logout-all` or admin emergency revocation, rotate affected secrets, track via `super_admin_security_incidents`.
4. **Payment / Webhook Incident:** Check `payment_webhook_events` and `finance_webhook_events`, verify HMAC secrets, reconcile via `FinanceSettlementService` — never retry payouts blindly or alter claim decisions.
5. **OCR / AI Outage:** Inspect `GET /api/v1/super-admin/system/jobs`, pause/disable optional AI (`INSUREMATE_ENABLED=false`), route documents to manual human verification — never fabricate results.
6. **Email / Notification Outage:** Inspect `notification_outbox` dead-letter queue, verify Brevo/SMTP credentials, retry safely without altering claim state.
7. **Storage / Document Access Incident:** Inspect signed-URL issuance logs, verify bucket privacy and RLS policies, revoke compromised signing secrets.
