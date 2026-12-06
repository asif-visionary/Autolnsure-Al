# AutoInsure AI — Investigation Notes & Historical Integrity

- **Persistence:** All drafts, submitted notes, and addenda are persisted in `fraud_investigation_notes` in PostgreSQL and logged in `fraud_investigation_events` and `staff_audit_logs`.
- **Immutability:** Once a note has `note_status = "submitted"` or `"addendum"`, `PUT /api/v1/staff/fraud/drafts/{draft_id}` rejects edits with `409 Conflict` (`IMMUTABLE_INVESTIGATION_NOTE`). Corrections must be recorded as a new `addendum` referencing `parent_note_id`.
- **AI Draft Assistance:** `GET /api/v1/staff/fraud/investigations/{investigation_id}/assistant-draft` provides optional non-binding draft checklists labeled `"AI-generated draft assistance — human review required."` (`is_ai_assisted_draft = true`).
