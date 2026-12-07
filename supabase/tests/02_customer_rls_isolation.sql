-- pgTAP: Cross-customer RLS isolation tests (Customer A vs Customer B, USING & WITH CHECK, missing JWT)
BEGIN;
SELECT plan(11);

-- Seed two isolated test customers inside rolled-back transaction
INSERT INTO customer_profiles (id, display_name, preferred_language)
VALUES
  ('11111111-1111-1111-1111-111111111111', 'pgTAP Customer A', 'en'),
  ('22222222-2222-2222-2222-222222222222', 'pgTAP Customer B', 'en');

INSERT INTO user_roles (id, user_id, role)
VALUES
  (gen_random_uuid(), '11111111-1111-1111-1111-111111111111', 'customer'),
  (gen_random_uuid(), '22222222-2222-2222-2222-222222222222', 'customer');

INSERT INTO notifications (id, customer_id, channel, event_type, dedup_key, title, body)
VALUES
  (gen_random_uuid(), '11111111-1111-1111-1111-111111111111', 'in_app', 'test', 'pgtap-a', 'Title A', 'Body A'),
  (gen_random_uuid(), '22222222-2222-2222-2222-222222222222', 'in_app', 'test', 'pgtap-b', 'Title B', 'Body B');

INSERT INTO grievances (id, grievance_reference, customer_id, category, subject, description, idempotency_key)
VALUES
  (gen_random_uuid(), 'GRV-PGTAP-A', '11111111-1111-1111-1111-111111111111', 'claim_delay', 'Subj A', 'Desc A', 'idem-a'),
  (gen_random_uuid(), 'GRV-PGTAP-B', '22222222-2222-2222-2222-222222222222', 'claim_delay', 'Subj B', 'Desc B', 'idem-b');

-- Temporary transaction-scoped DELETE grant to verify RLS blocks cross-customer deletion (rolled back at end)
GRANT DELETE ON TABLE public.grievances TO authenticated;

-- 1. Missing JWT identity denies access (auth.uid() IS NULL -> 0 rows)
SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub', '', true);
SELECT set_config('request.jwt.claims', '', true);
SELECT is(
  (SELECT count(*)::int FROM customer_profiles),
  0,
  'Missing JWT identity must return 0 customer_profiles rows'
);

-- 2. Customer A reads only Customer A profile
SELECT set_config('request.jwt.claim.sub', '11111111-1111-1111-1111-111111111111', true);
SELECT set_config('request.jwt.claims', '{"sub":"11111111-1111-1111-1111-111111111111","role":"authenticated"}', true);
SELECT is(
  (SELECT count(*)::int FROM customer_profiles),
  1,
  'Customer A can see only their own profile'
);

-- 3. Customer A cannot read Customer B notifications
SELECT is(
  (SELECT count(*)::int FROM notifications WHERE customer_id = '22222222-2222-2222-2222-222222222222'),
  0,
  'Customer A cannot read Customer B notifications'
);

-- 4. Customer A cannot update Customer B profile (0 rows affected)
WITH upd AS (
  UPDATE customer_profiles SET display_name = 'Tampered'
  WHERE id = '22222222-2222-2222-2222-222222222222'
  RETURNING id
)
SELECT is((SELECT count(*)::int FROM upd), 0, 'Customer A cannot update Customer B profile');

-- 5. Customer A can update own profile
WITH upd AS (
  UPDATE customer_profiles SET display_name = 'Updated Cust A'
  WHERE id = '11111111-1111-1111-1111-111111111111'
  RETURNING id
)
SELECT is((SELECT count(*)::int FROM upd), 1, 'Customer A can update own profile');

-- 6. Customer A cannot insert grievance pretending to be Customer B (WITH CHECK)
SELECT throws_ok(
  $$ INSERT INTO grievances (id, grievance_reference, customer_id, category, subject, description, idempotency_key)
     VALUES (gen_random_uuid(), 'GRV-FORGE', '22222222-2222-2222-2222-222222222222', 'claim_delay', 'Forge', 'Forge desc', 'idem-f'); $$,
  '42501',
  NULL,
  'Customer A cannot insert grievance for Customer B (WITH CHECK)'
);

-- 7. Customer A cannot reassign own grievance ownership to Customer B (WITH CHECK)
SELECT throws_ok(
  $$ UPDATE grievances SET customer_id = '22222222-2222-2222-2222-222222222222'
     WHERE grievance_reference = 'GRV-PGTAP-A'; $$,
  '42501',
  NULL,
  'Customer A cannot transfer grievance ownership to Customer B'
);

-- 8. Customer A cannot delete Customer B grievance
WITH del AS (
  DELETE FROM grievances WHERE grievance_reference = 'GRV-PGTAP-B' RETURNING id
)
SELECT is((SELECT count(*)::int FROM del), 0, 'Customer A cannot delete Customer B grievance');

-- 9. Customer A cannot self-elevate role in user_roles
SELECT throws_ok(
  $$ UPDATE user_roles SET role = 'admin' WHERE user_id = '11111111-1111-1111-1111-111111111111'; $$,
  '42501',
  NULL,
  'Customer A cannot escalate role to admin'
);

-- 10. Customer B sees only Customer B grievance
SELECT set_config('request.jwt.claim.sub', '22222222-2222-2222-2222-222222222222', true);
SELECT set_config('request.jwt.claims', '{"sub":"22222222-2222-2222-2222-222222222222","role":"authenticated"}', true);
SELECT is(
  (SELECT array_agg(grievance_reference)::text FROM grievances),
  '{GRV-PGTAP-B}',
  'Customer B sees only Customer B grievances'
);

-- 11. Anonymous role cannot read customer_profiles
RESET ROLE;
SET LOCAL ROLE anon;
SELECT throws_ok(
  $$ SELECT id FROM customer_profiles; $$,
  '42501',
  NULL,
  'anon must be denied SELECT on customer_profiles'
);

SELECT * FROM finish();
ROLLBACK;
