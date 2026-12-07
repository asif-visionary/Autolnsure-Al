-- pgTAP: Verify RLS enablement, role attributes, grants, and function search_path hardening
BEGIN;
SELECT plan(10);

-- 1. All public tables have RLS enabled
SELECT is(
  (SELECT count(*)::int FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
   WHERE n.nspname = 'public' AND c.relkind = 'r' AND NOT c.relrowsecurity),
  0,
  'Every table in public schema must have RLS enabled'
);

-- 2. anon, authenticated, and autoinsure_app must NOT have BYPASSRLS or SUPERUSER
SELECT is(
  (SELECT count(*)::int FROM pg_roles
   WHERE rolname IN ('anon', 'authenticated', 'autoinsure_app')
     AND (rolbypassrls OR rolsuper)),
  0,
  'Application and Supabase client roles must not have BYPASSRLS or SUPERUSER'
);

-- 3. autoinsure_app has no CREATEDB, CREATEROLE, or REPLICATION
SELECT is(
  (SELECT count(*)::int FROM pg_roles
   WHERE rolname = 'autoinsure_app' AND (rolcreatedb OR rolcreaterole OR rolreplication)),
  0,
  'autoinsure_app must not have CREATEDB, CREATEROLE, or REPLICATION'
);

-- 4. anon has zero grants on customer_profiles, claims, payments, grievances
SELECT is(
  (SELECT count(*)::int FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND grantee IN ('anon', 'PUBLIC')
     AND table_name IN ('customer_profiles', 'vehicles', 'policies', 'claims', 'payments', 'grievances', 'privacy_requests')),
  0,
  'anon and PUBLIC must have zero grants on customer-owned tables'
);

-- 5. Client roles have zero grants on internal tables; autoinsure_app has no alembic_version access and no DELETE/TRUNCATE on internal app tables
SELECT is(
  (SELECT count(*)::int FROM information_schema.role_table_grants
   WHERE table_schema = 'public'
     AND (
       (grantee IN ('anon', 'authenticated', 'PUBLIC')
        AND table_name IN ('alembic_version', 'payment_webhook_events', 'notification_webhook_events', 'claim_provider_events', 'service_integration_events', 'claim_model_versions'))
       OR (grantee = 'autoinsure_app' AND table_name = 'alembic_version')
       OR (grantee = 'autoinsure_app' AND privilege_type IN ('DELETE', 'TRUNCATE')
           AND table_name IN ('payment_webhook_events', 'notification_webhook_events', 'claim_provider_events', 'service_integration_events', 'claim_model_versions'))
     )),
  0,
  'Client roles denied internal tables; autoinsure_app denied alembic_version and DELETE/TRUNCATE on internal app tables'
);

-- 6. autoinsure_app cannot DELETE/UPDATE append-only audit tables
SELECT is(
  (SELECT count(*)::int FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND grantee = 'autoinsure_app'
     AND privilege_type IN ('UPDATE', 'DELETE', 'TRUNCATE')
     AND table_name IN ('auth_audit_events', 'payment_audit_events', 'claim_events', 'consent_records')),
  0,
  'autoinsure_app must not have UPDATE/DELETE/TRUNCATE on append-only audit tables'
);

-- 7. autoinsure_app has SELECT-only on reference tables
SELECT is(
  (SELECT count(*)::int FROM information_schema.role_table_grants
   WHERE table_schema = 'public' AND grantee = 'autoinsure_app'
     AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
     AND table_name IN ('garages', 'garage_services', 'insurers', 'knowledge_articles')),
  0,
  'autoinsure_app must have SELECT-only on reference tables'
);

-- 8. Future tables created by postgres in public/global do not grant PUBLIC/anon/authenticated
SELECT is(
  (SELECT count(*)::int FROM pg_default_acl
   WHERE defaclrole = 'postgres'::regrole AND defaclobjtype = 'r'
     AND defaclnamespace IN (0, 'public'::regnamespace)
     AND (defaclacl::text LIKE '%anon=%' OR defaclacl::text LIKE '%authenticated=%')),
  0,
  'Default table ACLs for postgres must not auto-grant anon or authenticated'
);

-- 9. SECURITY DEFINER functions in public have explicit search_path
SELECT is(
  (SELECT count(*)::int FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
   WHERE n.nspname = 'public' AND p.prosecdef = true
     AND (p.proconfig IS NULL OR NOT EXISTS (
       SELECT 1 FROM unnest(p.proconfig) cfg WHERE cfg LIKE 'search_path=%'
     ))),
  0,
  'All SECURITY DEFINER functions in public must fix search_path'
);

-- 10. autoinsure_app is denied SELECT on alembic_version
SELECT throws_ok(
  $$ SET LOCAL ROLE autoinsure_app; SELECT * FROM alembic_version; $$,
  '42501',
  NULL,
  'autoinsure_app must receive permission denied on alembic_version'
);

SELECT * FROM finish();
ROLLBACK;
