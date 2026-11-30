# Customer Support Tickets (`M12`)

## Lifecycle & Ownership
- `support_tickets` enforces `Idempotency-Key` (`uq_support_tickets_customer_idem`), unique `ticket_reference` (`TKT-YYYYMMDD-XXXXXX`), and ownership verification on any linked `related_claim_id`, `related_policy_id`, `related_vehicle_id`, or `related_payment_id` (`404` on mismatch).
- `SUPPORT_TICKET_TRANSITIONS` governs `open`, `submitted`, `assigned`, `in_progress`, `awaiting_customer`, `awaiting_internal_team`, `escalated`, `resolved`, `closed`, and `reopened`.

## Message Visibility & Attachments
- `support_ticket_messages.visibility` separates `customer_visible` from `internal_only` notes at both the repository query level and PostgreSQL RLS (`USING (customer_id = auth.uid() AND visibility = 'customer_visible')`).
- `POST /customer/support/tickets/{id}/attachments` links only clean, customer-owned `documents` records and blocks `infected` / `quarantined` files (`403 DOCUMENT_QUARANTINED`).
- Escalation, reopen, and 1–5 star feedback (restricted to `resolved`/`closed` tickets) are persisted and audited.
