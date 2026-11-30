# Supabase Integration — AutoInsure AI

## 1. Separation of Responsibilities
- **Backend (`FastAPI` + `SQLAlchemy 2.x` + `Psycopg 3`):** Owns all PostgreSQL business data, migrations (`Alembic`), JWT verification (Supabase JWKS/issuer/audience), and customer-ownership checks.
- **Frontend (`React` + `@supabase/supabase-js`):** Uses only `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` for **Supabase Auth** and **Supabase Storage** signed upload/download flows. Never embeds `DB_PASSWORD`, PostgreSQL connection strings, or `SUPABASE_SERVICE_ROLE_KEY`.

## 2. Security & RLS Considerations
- **Important RLS Note:** Connecting via the Supabase Session Pooler as the project owner role (`postgres.nbrrvlrplwjzhbhgnaip`) can bypass standard PostgreSQL Row-Level Security unless `FORCE ROW LEVEL SECURITY` is set or a least-privilege non-owner application role is used.
- Therefore:
  1. Every FastAPI customer query and mutation enforces `customer_id == principal.user_id` server-side from the verified Supabase JWT (`404` on unauthorized/missing IDs).
  2. Migrations enable and force PostgreSQL RLS (`ENABLE ROW LEVEL SECURITY` + `FORCE ROW LEVEL SECURITY`) across customer tables.
  3. Before production launch, provision a dedicated least-privilege non-owner PostgreSQL role for runtime API queries alongside `apply_postgres_rls_context()`.


## 3. Supabase-Managed Schemas & Migrations
- `auth` (`auth.uid()`) and `storage.objects` are managed by Supabase (`supabase_auth_admin` / `supabase_storage_admin`).
- Migrations `20261130_0001`, `20261130_0002`, and `20261130_0003` guard `auth.uid()` creation and `storage.objects` policy statements so they run cleanly on both managed Supabase PostgreSQL and standalone PostgreSQL.
