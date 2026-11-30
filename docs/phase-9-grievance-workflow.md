# Phase 9 — Grievance & Escalation Workflow

## Data Model & Isolation
- Tables: `grievances`, `grievance_events`, `grievance_messages`, `grievance_attachments`.
- Distinct from `support_tickets` (`services`); supports optional linkage to `claims`, `policies`, `payments`, and `support_tickets` after verifying customer ownership (`404` on mismatch).
- Visibility-split: `grievance_messages.visibility IN ('customer_visible', 'internal_only')` enforced in both service queries and PostgreSQL RLS.

## Lifecycle & Escalation
- Tiers: `level_1_support` -> `level_2_grievance_officer` -> `level_3_principal_officer`.
- Target SLA: 15-day resolution target (`sla_due_at`), explicitly labeled as platform target SLA.
- External insurer / Bima Bharosa API status defaults to `not_configured` unless `EXTERNAL_GRIEVANCE_PROVIDER_MODE=configured`.
- Regulator guidance provides verified reference links to IRDAI Bima Bharosa (`https://bimabharosa.irdai.gov.in`) and Council for Insurance Ombudsmen (`https://www.cioins.co.in`).
