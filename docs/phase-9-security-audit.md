# Phase 9 — Security & Privacy Audit Summary

## Verified Controls
- **Zero Cross-Customer Leakage (IDOR):** Notification detail, mark-read, grievance detail/messages/attachments/escalate/reopen/feedback, policy comparison, settings, and privacy deletion cancellation enforce `customer_id == principal.user_id` (returning `404` on mismatch) plus PostgreSQL RLS in migration `20261130_0011`.
- **Visibility-Split Isolation:** `grievance_messages` restricts customer queries and PostgreSQL RLS to `visibility = 'customer_visible'`; `internal_only` notes are never returned to customers.
- **Webhook Signature Verification:** `POST /api/v1/webhooks/notifications/{provider_name}` verifies `X-Notification-Signature` via HMAC-SHA256 (`hmac.compare_digest`) over raw bytes and deduplicates by `(provider_name, provider_event_id)`. `notification_webhook_events` has RLS enabled with zero customer policies.
- **Honest Provider States:** Unconfigured Email, SMS (TRAI/DLT), WhatsApp Business, and External Grievance adapters report `"unavailable"` / `"not_configured"` rather than fabricating delivery.
- **Safe Account Deletion:** Checks active policies, open claims, pending payments/refunds, and open grievances before allowing `deletion_pending`, and never destructively deletes financial/claim audit logs.
