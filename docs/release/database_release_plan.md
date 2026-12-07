# Production Database Release Plan — AutoInsure AI

- **Migration Chain:** `20261130_0001` through `20261207_0028` (`20261207_0028_security_rls_and_grants_hardening.py`).
- **Compatibility Strategy:** Forward-compatible expand-and-contract migrations; never reset Production DB or run destructive drops during app startup.
- **Pre-Migration Requirements:**
  1. Verify fresh encrypted PostgreSQL snapshot & WAL/PITR availability before `alembic upgrade head`.
  2. Apply `0028` in Staging first and execute `supabase/tests/01..04_*.sql`.
  3. On failure, halt release, preserve diagnostic logs, and avoid blind downgrade migrations on Production data.
