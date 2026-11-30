# Database Role Model & Findings — AutoInsure AI

## 1. Role Hierarchy
- **`postgres` (Migration / Admin Role — `MIGRATION_DATABASE_URL`):** `rolbypassrls = true`, `rolcreaterole = true`. Used **only** by Alembic migrations.
- **`autoinsure_app` (Application Runtime Role — `DATABASE_URL`):** `NOLOGIN`, `rolsuper = false`, `rolbypassrls = false`, `rolcreatedb = false`, `rolcreaterole = false`, `rolreplication = false`.
- **`authenticated` / `anon`:** Standard Supabase roles (`rolbypassrls = false`). Supabase Data API is disabled.

## 2. Critical Audit Finding: Policy Role Target Mismatch (`TO authenticated` vs `autoinsure_app`)
During the Phase A `pg_policies` audit on live Supabase (`81` policies total):
- **`71` policies** target **`TO authenticated`**.
- **`10` policies** target **`{public}`**.
- **`0` policies** explicitly list **`autoinsure_app`**, and `autoinsure_app` is **not** currently a member of `authenticated`.

**Impact & Risk:** If FastAPI connects directly as `autoinsure_app` without `SET LOCAL ROLE authenticated` (or without adding `autoinsure_app` to the policies), PostgreSQL default-deny RLS will block all `71` `TO authenticated` tables (`42501` / `0` rows). Conversely, granting `authenticated` membership to `autoinsure_app` would also inherit `authenticated` table grants (such as column-level grants on `customer_profiles`).

**Recommended Migration Correction (Before Production Runtime Switch):**
Create a reviewed Alembic migration that explicitly adds `TO authenticated, autoinsure_app` (or switches runtime transactions via a controlled `SET LOCAL ROLE authenticated` after `autoinsure_app` login if `GRANT authenticated TO autoinsure_app` is evaluated and approved) while preserving `REVOKE` on internal/webhook/migration tables.

## 3. Procedure for Adding a New Customer-Owned Table Safely
1. Include `customer_id UUID NOT NULL REFERENCES customer_profiles(id) ON DELETE CASCADE` and an index on `(customer_id, created_at)`.
2. In the Alembic migration (`_is_postgres()`): `ENABLE ROW LEVEL SECURITY`, `REVOKE ALL ... FROM PUBLIC, anon`, grant only required CRUD to `authenticated`/`autoinsure_app`, and create `USING (customer_id = auth.uid()) WITH CHECK (customer_id = auth.uid())` policies.
3. Add cross-customer negative tests in `supabase/tests/` and `backend/tests/`.
