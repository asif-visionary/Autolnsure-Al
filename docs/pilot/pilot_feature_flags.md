# Pilot Feature Flags — AutoInsure AI

Managed in `feature_flags` table via `/api/v1/super-admin/feature-flags` and enforced server-side by `enforce_pilot_feature_gate` (`backend/app/core/pilot.py`).

| Flag Key | Default | Eligible Roles | Deactivation |
| :--- | :---: | :--- | :--- |
| `pilot.motor_claims` | `false` | `customer`, `claims_officer`, `operations_supervisor` | Set `enabled=false` via Super Admin API |
| `pilot.health_claims` | `false` | `customer`, `claims_officer` | `NOT_ENABLED_FOR_PILOT` by default |
| `pilot.life_claims` | `false` | `customer`, `claims_officer` | `NOT_ENABLED_FOR_PILOT` by default |
| `pilot.ai_assistant` | `false` | `customer`, staff (`copilot.use`) | Set `enabled=false` or `INSUREMATE_ENABLED=false` |
| `pilot.finance_settlement` | `false` | `finance_manager` | Set `enabled=false` (requires Finance sign-off) |
