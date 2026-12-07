# Production Rollback Runbook — AutoInsure AI

Extends [docs/release/rollback-procedure.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/release/rollback-procedure.md).

1. **Feature-Level Rollback:** Disable affected `feature_flags` via `PUT /api/v1/super-admin/feature-flags/{flag_key}` (`enabled=false`) or toggle `INSUREMATE_ENABLED=false` / `BREVO_WHATSAPP_ENABLED=false`.
2. **Application Rollback:** Stop rollout, preserve logs/metrics, redeploy previous known-good frontend & backend image digests, and re-run `production_smoke_tests.md`.
3. **Database Safety:** Never drop Production tables or delete submitted claims/payments/audit logs; use forward-compatible corrective migrations or approved PITR restore.
