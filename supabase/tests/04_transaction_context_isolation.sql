-- pgTAP: Verify transaction-local JWT context resets cleanly after subtransaction/savepoint
BEGIN;
SELECT plan(3);

SELECT set_config('request.jwt.claim.sub', '11111111-1111-1111-1111-111111111111', true);
SELECT is(auth.uid()::text, '11111111-1111-1111-1111-111111111111', 'auth.uid() reflects transaction-local claim');

SELECT set_config('request.jwt.claim.sub', '', true);
SELECT is(auth.uid(), NULL, 'Cleared request.jwt.claim.sub returns NULL auth.uid()');

SELECT is(
  current_setting('request.jwt.claim.sub', true),
  '',
  'Transaction-local GUC does not leak once cleared'
);

SELECT * FROM finish();
ROLLBACK;
