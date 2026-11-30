# RLS Test Strategy — AutoInsure AI

## 1. Defense-in-Depth Architecture
1. **FastAPI Application Layer:** Verifies Supabase RS256/ES256 JWT signatures, `aud`, `iss`, `exp`, and `sessions_revoked_after`; derives `principal.user_id` server-side; enforces `customer_id == principal.user_id` (`404` on mismatch).
2. **PostgreSQL Transaction Layer:** `apply_postgres_rls_context(session, user_id, role)` binds `request.jwt.claim.sub`, `request.jwt.claims`, `app.current_user_id`, and `app.current_role` using `set_config(..., true)` (`is_local = true`).
3. **Database RLS Layer:** All `90` `public` tables have `relrowsecurity = true`. `anon` and `PUBLIC` have zero grants on customer and internal tables.

## 2. Two-Tier Automated Verification
- **Tier 1 (pgTAP — `supabase/tests/*.sql`):**
  - `01_roles_and_grants.sql`: Verifies RLS enablement, `NOBYPASSRLS`, `PUBLIC`/`anon`/`authenticated` grant boundaries, default ACLs, and `SECURITY DEFINER` `search_path`.
  - `02_customer_rls_isolation.sql`: Cross-customer `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `USING` vs `WITH CHECK`, missing JWT denial, and role escalation rejection.
  - `03_append_only_and_internal_tables.sql`: Append-only audit enforcement, `internal_only` visibility split, and webhook table isolation.
  - `04_transaction_context_isolation.sql`: Verifies transaction-local `set_config(..., true)` reset.
- **Tier 2 (FastAPI + SQLAlchemy — `backend/tests/test_rls_policies.py`):**
  - `test_live_postgres_rls_policies`: Cross-customer isolation across Phase 1–4 tables.
  - `test_connection_pool_rls_context_isolation`: Single-connection pool (`pool_size=1, max_overflow=0`) verifying zero context leakage across commit and rollback.
- **Mutation Testing:** Executed in isolated local Supabase/CI databases by temporarily adding a permissive policy, confirming negative RLS tests fail, and reverting.
