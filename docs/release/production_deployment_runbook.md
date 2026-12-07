# Production Deployment Runbook — AutoInsure AI

Extends [docs/release/production-deployment.md](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/docs/release/production-deployment.md).

1. Verify clean Git commit, `GO` approval in `release_approval.md`, and verified Production secrets in secret manager.
2. Confirm PostgreSQL backup snapshot & run `scripts/validate_environment.py`.
3. Apply `alembic upgrade head` (`20261207_0028`) and verify `supabase/tests/01..04_*.sql`.
4. Deploy backend container (`backend/Dockerfile`) and verify `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/health/deps`.
5. Deploy frontend (`frontend/Dockerfile` or `vercel.json`), keep unapproved `pilot.*` flags `false`, and run `production_smoke_tests.md`.
