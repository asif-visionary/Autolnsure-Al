# Phase 9 — Security & Compliance Self-Audit Readiness

- **IDOR & RLS:** Ownership checks (`customer_id == principal.user_id`, returning `404` on mismatch) implemented across all Phase 9 endpoints; PostgreSQL RLS defined in `20261130_0011_phase9_communications_grievances_privacy.py`.
- **Visibility Split:** `grievance_messages` excludes `internal_only` notes in both service queries and PostgreSQL RLS.
- **Webhook Security:** `POST /api/v1/webhooks/notifications/{provider_name}` enforces HMAC-SHA256 (`hmac.compare_digest`) over raw bytes and deduplicates on `(provider_name, provider_event_id)`.
- **Provider Honesty:** Unconfigured Email, SMS (TRAI/DLT), WhatsApp Business, and External Insurer Grievance integrations report `unavailable` / `not_configured` rather than fabricating delivery.
- **Account Deletion Safeguards:** Blocking holds (`active_policy`, `open_claim`, `pending_payment_or_refund`, `open_grievance`) prevent premature deletion; financial/claim audit logs are never destructively cascade-deleted.
