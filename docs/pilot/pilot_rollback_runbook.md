# Pilot Rollback & Emergency Stop Runbook — AutoInsure AI

1. **Feature-Level Shutdown:** Toggle `pilot.*` feature flags to `enabled=false` via `PUT /api/v1/super-admin/feature-flags/{flag_key}` (`enforce_pilot_feature_gate` immediately blocks API access with `403 PILOT_FEATURE_DISABLED` without corrupting DB state).
2. **Full Pilot Suspension:** Enable Maintenance Window (`POST /api/v1/super-admin/maintenance`), halt new cohort invitations, preserve all claim/payment/audit records, and notify participants via approved channels.
3. **Deployment Rollback:** Revert application release per [docs/release/rollback-procedure.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/release/rollback-procedure.md) without deleting customer claims or financial records; reconcile pending transactions before reopening.
