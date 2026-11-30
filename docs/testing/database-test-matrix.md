# Database Security Test Matrix

| Category | Representative Tables (90 total in `public`) | RLS | Expected Grants (`autoinsure_app`) | Tests |
| :--- | :--- | :--- | :--- | :--- |
| **A. Customer-Owned** | `customer_profiles`, `vehicles`, `policies`, `claims`, `documents`, `payments`, `grievances`, `notifications`, `privacy_requests`, `ai_conversations` | Enabled | `SELECT, INSERT, UPDATE, DELETE` (scoped by RLS) | `02_customer_rls_isolation.sql`, `test_live_postgres_rls_policies` |
| **B. Visibility-Split / Staff-Restricted** | `grievance_messages`, `support_ticket_messages`, `claim_assessments`, `claim_decisions` | Enabled | Customer-visible rows only (`visibility = 'customer_visible'`) | `03_append_only_and_internal_tables.sql` |
| **C. Read-Only Reference** | `garages`, `garage_services`, `insurers`, `knowledge_articles`, `knowledge_chunks`, `claim_model_versions` | Enabled | `SELECT` only | `01_roles_and_grants.sql` |
| **D. Append-Only Audit / Events** | `auth_audit_events`, `payment_audit_events`, `claim_events`, `grievance_events`, `consent_records` | Enabled | `SELECT, INSERT` only (`UPDATE`/`DELETE` denied) | `01_roles_and_grants.sql`, `03_append_only_and_internal_tables.sql` |
| **E. Internal / System / Webhooks** | `alembic_version`, `payment_webhook_events`, `notification_webhook_events`, `claim_provider_events`, `service_integration_events` | Enabled | Denied to `anon`/`authenticated`; `alembic_version` denied to `autoinsure_app` | `01_roles_and_grants.sql`, `03_append_only_and_internal_tables.sql` |
