# Incident Response Procedure

1. **Triage & Containment:** Inspect `X-Request-ID` in structured backend logs; if credential compromise is suspected, revoke affected secrets/tokens (`POST /api/v1/auth/logout-all` for user sessions, rotate Razorpay/Brevo/Turnstile keys).
2. **Mitigation:** Disable affected optional channels (`BREVO_WHATSAPP_ENABLED=false`, `INSUREMATE_ENABLED=false`) or roll back deployment without altering customer data.
3. **Recovery & Postmortem:** Verify `/api/v1/health/ready`, reconcile pending Razorpay orders/webhooks, notify affected customers per DPDP Act timelines if personal data was impacted, and record root cause.
