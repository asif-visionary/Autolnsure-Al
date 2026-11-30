# Repair Management Architecture (`M09`)

## Overview
Repair tracking (`repair_jobs`, `repair_events`, `repair_estimates`, `repair_approvals`, `vehicle_deliveries`) links strictly to an existing `Claim`, `Vehicle`, and `Policy`. Customers can view progress, estimates, approvals, and delivery readiness, and acknowledge or dispute handover. Customers **cannot** alter `repair_status`, `garage_id`, or `approval_status`.

## Separated State Machines
1. **Claim Status** (`claims.customer_status` / `internal_status`)
2. **Repair Job Status** (`REPAIR_JOB_TRANSITIONS` in `backend/app/modules/services/state_machines.py`)
3. **Repair Estimate Status** (`ESTIMATE_TRANSITIONS`, preserving every `estimate_version`)
4. **Repair Approval Status** (`APPROVAL_TRANSITIONS`, updated only by authorized staff/surveyor/provider)
5. **Vehicle Delivery Status** (`DELIVERY_TRANSITIONS`: marking `repair_completed` never auto-marks `delivered`)

## Customer-Visible Timeline Isolation
`repair_events.customer_visible` separates internal garage/insurer notes from customer timeline events. Both `ServicesRepository.list_customer_visible_repair_events()` and PostgreSQL RLS (`USING (customer_id = auth.uid() AND customer_visible = true)`) enforce this boundary.
