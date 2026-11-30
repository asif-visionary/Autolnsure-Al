# Phase 9 — Notifications & Channel Architecture

## Overview
- **In-App Inbox:** Reuses `notifications` (`backend/app/modules/dashboard/models.py`) and adds `notification_preferences`, `notification_outbox`, `notification_delivery_attempts`, and `notification_webhook_events` (`backend/app/modules/phase9/models.py`, Alembic `20261130_0011`).
- **Provenance ("Why did I receive this?"):** Every outbox record stores `why_received_reason`, `source_reference_type`, and `source_reference_id`, surfaced in `GET /api/v1/customer/notifications` and `GET /api/v1/customer/notifications/{notification_id}`.
- **Channel Provider Honesty:**
  - `InAppProvider`: active and verified in-app inbox delivery (`delivered`).
  - `email`, `sms` (TRAI/DLT entity + sender ID required), and `whatsapp` (WhatsApp Business Phone ID + approved templates required): default to `UnavailableChannelProvider` (`status = "unavailable"`) when unconfigured — delivery is never simulated.
- **Webhooks:** `POST /api/v1/webhooks/notifications/{provider_name}` verifies `X-Notification-Signature` (HMAC-SHA256 over raw body) and deduplicates on `(provider_name, provider_event_id)`.
