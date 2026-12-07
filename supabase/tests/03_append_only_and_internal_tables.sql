-- pgTAP: Append-only audit tables, internal_only visibility split, and internal webhook isolation
BEGIN;
SELECT plan(5);

INSERT INTO customer_profiles (id, display_name)
VALUES ('33333333-3333-3333-3333-333333333333', 'Audit Test Customer');

INSERT INTO auth_audit_events (id, user_id, event_type, outcome)
VALUES
  (gen_random_uuid(), '33333333-3333-3333-3333-333333333333', 'auth.session_synced', 'success'),
  (gen_random_uuid(), '33333333-3333-3333-3333-333333333333', 'internal.role_assigned', 'success');

INSERT INTO grievances (id, grievance_reference, customer_id, category, subject, description, idempotency_key)
VALUES ('44444444-4444-4444-4444-444444444444', 'GRV-VIS-1', '33333333-3333-3333-3333-333333333333', 'claim_delay', 'Vis', 'Vis desc', 'idem-vis');

INSERT INTO grievance_messages (id, grievance_id, customer_id, sender_type, sender_reference, message, visibility)
VALUES
  (gen_random_uuid(), '44444444-4444-4444-4444-444444444444', '33333333-3333-3333-3333-333333333333', 'customer', 'u1', 'Visible msg', 'customer_visible'),
  (gen_random_uuid(), '44444444-4444-4444-4444-444444444444', '33333333-3333-3333-3333-333333333333', 'staff', 's1', 'Internal fraud note', 'internal_only');

-- Temporary transaction-scoped UPDATE/DELETE grants to verify RLS append-only enforcement (rolled back at end)
GRANT UPDATE, DELETE ON TABLE public.auth_audit_events TO authenticated;

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '33333333-3333-3333-3333-333333333333', true);
SELECT set_config('request.jwt.claims', '{"sub":"33333333-3333-3333-3333-333333333333","role":"authenticated"}', true);

-- 1. Customer cannot see internal.* audit events
SELECT is(
  (SELECT count(*)::int FROM auth_audit_events WHERE event_type LIKE 'internal.%'),
  0,
  'Customer cannot read internal.* auth_audit_events'
);

-- 2. Customer cannot update auth_audit_events (append-only)
WITH upd AS (
  UPDATE auth_audit_events SET outcome = 'failure' RETURNING id
)
SELECT is((SELECT count(*)::int FROM upd), 0, 'Customer cannot update auth_audit_events');

-- 3. Customer cannot delete auth_audit_events (append-only)
WITH del AS (
  DELETE FROM auth_audit_events RETURNING id
)
SELECT is((SELECT count(*)::int FROM del), 0, 'Customer cannot delete auth_audit_events');

-- 4. Customer cannot see internal_only grievance_messages
SELECT is(
  (SELECT count(*)::int FROM grievance_messages WHERE visibility = 'internal_only'),
  0,
  'Customer cannot read internal_only grievance_messages'
);

-- 5. Authenticated customer cannot read payment_webhook_events
SELECT throws_ok(
  $$ SELECT id FROM payment_webhook_events; $$,
  '42501',
  NULL,
  'authenticated must be denied SELECT on payment_webhook_events'
);

SELECT * FROM finish();
ROLLBACK;
