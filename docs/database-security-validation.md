# Database Security Validation & Foundation Sign-Off — AutoInsure AI

**Date:** 2026-11-30  
**Supabase Project Reference:** `nbrrvlrplwjzhbhgnaip`  
**Alembic Revision Verified:** `20261130_0012 (head)`  
**PostgreSQL Version:** `PostgreSQL 17.12` (via Supabase Session Pooler, `ssl=on`)

---

## 1. Executive Validation Status

| Validation Area | Status | Evidence & Notes |
| :--- | :--- | :--- |
| **90 `public` Tables Inventory & RLS Enablement** | **PASS** | All `90` tables in `public` have `relrowsecurity = true` (`NO_RLS: []`) |
| **Least-Privilege Grants & Remediation (`20261130_0012`)** | **PASS** | Revoked default Supabase `PUBLIC`/`anon` grants on Phase 7–9 & internal tables; `INTERNAL_AUTH_GRANTS: []`; only public directory/KB tables retain `anon` read-only grants |
| **Role & `BYPASSRLS` Assessment** | **PARTIAL** | `anon` and `authenticated` have `rolbypassrls = false`, whereas `postgres` (Session Pooler owner) has `rolbypassrls = true`. FastAPI enforces `customer_id == principal.user_id` on all endpoints; a least-privilege non-owner runtime role is required before production |
| **FastAPI Ownership & Cross-Customer Isolation Tests** | **PASS** | `156 passed` in `pytest` (SQLite in-memory + FastAPI auth/IDOR/visibility-split/webhook/payment tests) |
| **Isolated Live PostgreSQL RLS Execution (`test_live_postgres_rls_policies`)** | **NOT RUN / BLOCKED** | Skipped (`1 skipped`) because Docker daemon is not running (`//./pipe/docker_engine` unavailable) and no isolated local PostgreSQL instance is installed; destructive RLS tests are intentionally never run against the main Supabase project |

---

## 2. Role & Grant Assessment

- **`postgres` (current Session Pooler connection role):** `rolsuper = false`, `rolbypassrls = true`. Because `postgres` bypasses RLS, RLS alone does not protect FastAPI queries executed as `postgres`; server-side `customer_id == principal.user_id` filtering in FastAPI services/repositories is mandatory and enforced.
- **`authenticated` & `anon`:** `rolbypassrls = false`.
- **Supabase Data API:** Disabled (`Data API` is off; business data flows exclusively through FastAPI).

---

## 3. Remediation Performed (`20261130_0012_least_privilege_grants_hardening.py`)

During Stage 1 inspection of `information_schema.role_table_grants`, we observed that Supabase's default schema privileges granted `ALL` (`DELETE, INSERT, REFERENCES, SELECT, TRIGGER, TRUNCATE, UPDATE`) to `anon` and `authenticated` on tables created in Migrations `0009` (Phase 7), `0010` (Phase 8), and `0011` (Phase 9), as well as `alembic_version`.

**Remediation Applied (`20261130_0012`):**
1. Executed `REVOKE ALL ON TABLE ... FROM PUBLIC, anon, authenticated;` on `alembic_version`, `claim_model_versions`, `claim_provider_events`, `notification_webhook_events`, `payment_webhook_events`, and `service_integration_events`.
2. Executed `REVOKE ALL ON TABLE ... FROM PUBLIC, anon, authenticated;` followed by `GRANT SELECT, INSERT, UPDATE ON TABLE ... TO authenticated;` on all 29 customer-scoped Phase 7–9 tables (`ai_*`, `customer_settings`, `deletion_holds`, `grievance*`, `notification_*`, `privacy_requests`, `repair_*`, `roadside_*`, `support_ticket*`, `surveyor_*`, `vehicle_deliveries`).
3. Re-verified via read-only query on live Supabase:
   - `REMAINING_ANON_OR_PUBLIC_GRANTS`: Only `garages`, `garage_services`, `insurer_garage_networks`, `knowledge_articles`, `knowledge_chunks`.
   - `INTERNAL_AUTH_GRANTS`: `[]`.

---

## 4. Table Inventory Summary (All 90 `public` Tables)

All `90` tables in `public` have **RLS Enabled (`relrowsecurity = true`)**:
- **Identity, Auth & Privacy (8 tables):** `customer_profiles`, `user_roles`, `consent_records`, `policy_link_requests`, `auth_audit_events`, `customer_settings`, `privacy_requests`, `deletion_holds` — Customer/PII (`authenticated` scoped to `auth.uid()`).
- **Dashboard, Vehicles & Policies (13 tables):** `vehicles`, `vehicle_documents`, `vehicle_verification_records`, `policies`, `policy_addons`, `policy_coverages`, `policy_documents`, `policy_exclusions`, `policy_vehicle_associations`, `renewal_requests`, `policy_change_requests`, `policy_cancellation_requests`, `insurance_quotes`, `insurance_proposals`, `insurers`, `customer_activity_events`, `avatar_upload_sessions` — Customer/Financial (`authenticated` scoped to `auth.uid()`; `insurers` internal/admin).
- **Claims & Document Intelligence (20 tables):** `claims`, `claim_damage_details`, `claim_document_requirements`, `claim_documents`, `claim_events`, `claim_information_requests`, `claim_information_responses`, `claim_correction_requests`, `claim_assessments`, `claim_decisions`, `claim_settlements`, `claim_provider_events`, `documents`, `document_ocr_results`, `document_extracted_fields`, `document_verification_results`, `document_processing_jobs`, `document_correction_requests`, `claim_predictions`, `claim_prediction_explanations`, `claim_prediction_outcomes`, `claim_model_versions` — Confidential/Claims/ML (`claim_provider_events` and `claim_model_versions` internal-only).
- **Payments & Reconciliation (8 tables):** `premium_obligations`, `payment_orders`, `payment_attempts`, `payments`, `payment_webhook_events`, `refunds`, `payment_receipts`, `payment_audit_events` — Financial (`payment_webhook_events` internal-only).
- **Services, Garages, Roadside & Support (14 tables):** `garages`, `garage_services`, `insurer_garage_networks`, `repair_jobs`, `repair_estimates`, `repair_approvals`, `repair_events`, `surveyor_assignments`, `surveyor_appointments`, `vehicle_deliveries`, `roadside_assistance_requests`, `roadside_provider_assignments`, `roadside_service_events`, `service_integration_events`, `support_tickets`, `support_ticket_messages` (visibility-split), `support_ticket_attachments`.
- **InsureMate AI & Knowledge Base (8 tables):** `ai_conversations`, `ai_messages`, `ai_message_sources`, `ai_feedback`, `ai_handoffs`, `ai_preferences`, `knowledge_articles`, `knowledge_chunks`.
- **Notifications, Grievances & Metadata (9 tables):** `notifications`, `notification_preferences`, `notification_outbox`, `notification_delivery_attempts`, `notification_webhook_events`, `grievances`, `grievance_events`, `grievance_messages` (visibility-split), `grievance_attachments`, `alembic_version`.

---

## 5. Remaining Risks & Sign-Off Conditions
1. **Isolated PostgreSQL RLS Test (`NOT RUN`):** Run `TEST_DATABASE_URL=<isolated_postgres_url> pytest backend/tests/test_rls_policies.py -v` once Docker Desktop or an isolated staging PostgreSQL instance is started.
2. **Runtime Database Role (`PARTIAL`):** Provision a dedicated non-owner PostgreSQL role without `BYPASSRLS` for FastAPI runtime queries before production deployment.


---

## 6. Runtime Role Hardening & RLS Context Architecture (`20261130_0013`)

- **Connection Separation:**
  - `MIGRATION_DATABASE_URL` (`build_migration_database_url()`): Dedicated administrative/migration URL used exclusively by `alembic/env.py`.
  - `DATABASE_URL` / `DB_*` (`build_database_url()`): Application runtime URL for FastAPI.
- **Least-Privilege Runtime Role (`autoinsure_app`):**
  - Created in `20261130_0013` with `NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION`.
  - Granted `SELECT` only on reference/directory/KB tables, `SELECT, INSERT` on append-only audit/event tables, `SELECT, INSERT, UPDATE` on webhook/integration tables, `SELECT, INSERT, UPDATE, DELETE` on customer transactional tables, and **zero** access to `alembic_version`.
  - Default privileges for future tables/sequences created by `postgres` in `public` revoked from `PUBLIC`, `anon`, and `authenticated`.
- **Transaction-Scoped RLS Context (`Option B + Supabase auth.uid()`):**
  - Inspected live Supabase `auth.uid()` definition: reads `request.jwt.claim.sub` and `request.jwt.claims`.
  - `apply_postgres_rls_context(session, user_id, role)` binds `request.jwt.claim.sub`, `request.jwt.claims`, `app.current_user_id`, and `app.current_role` using `set_config(..., true)` (`is_local = true`), so context is strictly transaction-scoped, cleared on commit/rollback across pooled connections, and denies access when unset (`auth.uid() IS NULL`).
- **Operator Activation Step (Out-of-Band):**
  - Set a strong password locally on `autoinsure_app` (`ALTER ROLE autoinsure_app WITH LOGIN PASSWORD '...';`) and switch runtime `DB_USER=autoinsure_app.nbrrvlrplwjzhbhgnaip` in `backend/.env` while keeping `MIGRATION_DATABASE_URL` separate.
