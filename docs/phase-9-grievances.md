# Phase 9 — Grievances & Escalations

## Domain Separation
- `grievances`, `grievance_events`, `grievance_messages`, and `grievance_attachments` are strictly separate from Phase 7 `support_tickets`.
- Customers can optionally link `related_claim_id`, `related_policy_id`, `related_payment_id`, or `related_ticket_id`; ownership is verified (`404` on mismatch).
- `grievance_messages` enforces `visibility = 'customer_visible'` in ORM queries and PostgreSQL RLS (`internal_only` notes are never exposed to customers).

## Escalation & External Registration
- Internal escalation tiers: `level_1_support` -> `level_2_grievance_officer` -> `level_3_principal_officer`.
- `external_insurer_status` defaults to `"not_configured"` unless `EXTERNAL_GRIEVANCE_PROVIDER_MODE=configured`.
- Provides verified reference links to IRDAI Bima Bharosa (`https://bimabharosa.irdai.gov.in`) and Council for Insurance Ombudsmen (`https://www.cioins.co.in`).
