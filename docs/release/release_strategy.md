# Production Release Strategy — AutoInsure AI

- **Deployment Model:** Staged release with feature-flag gating (`feature_flags` + `enforce_pilot_feature_gate`) rather than unverified big-bang traffic cutover.
- **Artifact Promotion:** Single reviewed Git commit + clean working tree -> Staging deployment & UAT sign-off -> Controlled Pilot -> Production deployment (`backend/Dockerfile`, `frontend/Dockerfile` / `vercel.json`).
- **Safety Invariants:** No deployment from an uncommitted working tree; backward-compatible Alembic migrations applied before app rollout; zero demo accounts or `sandbox_fixture` providers in Production.
