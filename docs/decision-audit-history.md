# AutoInsure AI — Decision Audit History & Versioning

- **Append-Only Audit Table:** `motor_claim_decision_events` records every action (`decision_review_opened`, `decision_draft_created`, `decision_draft_updated`, `decision_submitted`, `decision_second_approved`, `decision_returned`, `decision_referred_to_insurer`, `decision_superseded`) with `actor_user_id`, `actor_role`, `previous_status`, `new_status`, `reason`, `request_id`, and `created_at`.
- **Immutability & Versioning:** Submitted decisions reject edits (`409 IMMUTABLE_DECISION`). Corrections create a new version linked via `previous_decision_id`, marking the prior version `SUPERSEDED` upon submission.
