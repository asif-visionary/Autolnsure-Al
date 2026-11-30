# Phase 9 — Communications & Notification Architecture

## Overview
- Reuses `notifications` (`dashboard/models.py`) for the customer in-app inbox.
- Adds `notification_preferences`, `notification_outbox`, `notification_delivery_attempts`, and `notification_webhook_events` (`phase9/models.py`, Alembic `20261130_0011`).
- Every dispatched notification records `why_received_reason`, `source_reference_type`, and `source_reference_id`.

## Channel Provider Honesty
- `InAppProvider` stores verified in-app notifications in `notifications`.
- `UnavailableChannelProvider` is the default for `email`, `sms` (requires TRAI/DLT entity + sender ID), and `whatsapp` (requires Business Phone ID + approved templates) when credentials/registrations are absent, reporting `status = "unavailable"`.
- Signed delivery webhooks (`POST /api/v1/webhooks/notifications/{provider_name}`) verify `X-Notification-Signature` via HMAC-SHA256 over raw request bytes and deduplicate on `(provider_name, provider_event_id)`.
