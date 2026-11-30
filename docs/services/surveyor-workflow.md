# Surveyor Workflow (`M09`)

## Assignments & Appointments
- `surveyor_assignments` stores customer-safe surveyor display name, license/reference ID, organization reference, and contact instructions — never private personal phone/address data.
- `surveyor_appointments` tracks `requested`, `pending_confirmation`, `confirmed`, `reschedule_requested`, `rescheduled`, `completed`, `cancelled`, `unable_to_schedule`, and `expired`.

## Guardrails
- Customer appointment requests (`POST /customer/claims/{claim_id}/surveyor-appointment-requests`) require an active submitted claim, a future timestamp, and block duplicate active appointments (`409 DUPLICATE_APPOINTMENT_REQUEST`).
- A customer request enters `requested` — confirmation requires an authorized staff/provider update (`POST /internal/services/surveyor-appointments/{id}/status`).
- Reschedule requests (`POST /customer/surveyor-appointments/{id}/reschedule-requests`) are blocked for past-due confirmed appointments (`409 APPOINTMENT_PAST_DUE`) or terminal states.
