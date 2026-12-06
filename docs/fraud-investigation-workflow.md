# AutoInsure AI — Fraud Investigation Workflow & Status Lifecycle

1. **Trigger:** When `MotorClaimMLOrchestrator` records a `HIGH` or `CRITICAL` fraud assessment (or a Claims Officer records `escalated_to_fraud`), `FraudInvestigationService.create_investigation_if_triggered` creates a `MotorFraudInvestigation` (preventing duplicate open cases per claim).
2. **Assignment:** Selects the least-loaded active, available `fraud_investigator` within `maximum_active_assignments`. If none is available, sets `assignment_status = "UNASSIGNED"` and notifies `operations_supervisor` / `admin`.
3. **Controlled Status Transitions:**
   - `NEW` → `ASSIGNED` | `UNDER_INVESTIGATION` | `ESCALATED`
   - `ASSIGNED` → `UNDER_INVESTIGATION` | `ADDITIONAL_EVIDENCE_REQUIRED` | `ESCALATED`
   - `UNDER_INVESTIGATION` → `ADDITIONAL_EVIDENCE_REQUIRED` | `ESCALATED` | `AWAITING_SUPERVISOR_REVIEW` | `COMPLETED`
   - `ADDITIONAL_EVIDENCE_REQUIRED` → `UNDER_INVESTIGATION` | `ESCALATED` | `COMPLETED`
   - `ESCALATED` → `AWAITING_SUPERVISOR_REVIEW` | `UNDER_INVESTIGATION`
   - `AWAITING_SUPERVISOR_REVIEW` / `COMPLETED` → `CLOSED` (supervisor/admin only)
4. **Completion:** Records `FraudInvestigationOutcome` (`NO_SIGNIFICANT_CONCERN_IDENTIFIED`, `INCONSISTENCY_REQUIRES_CLARIFICATION`, `ADDITIONAL_EVIDENCE_REQUIRED`, `FURTHER_INVESTIGATION_RECOMMENDED`, `REFERRED_FOR_AUTHORISED_REVIEW`, `INSUFFICIENT_INFORMATION`) — never an automatic legal determination of fraud.
