# AutoInsure AI — Phase 2 Independent QA, Performance, Accessibility & Security Audit

**Audit Date:** 2026-11-30  
**Scope:** Reviews 1–7 covering Dashboard correctness, Data consistency, Profile security, Avatar storage security, Authorization & PostgreSQL RLS, UI/Accessibility, and Performance/Query Efficiency.  
**Post-Remediation Verification Observed:**
- Backend (`backend/`): `ruff check app tests` (`All checks passed!`), `mypy app` (`Success: no issues found in 34 source files`), `pytest -v` (**34 passed, 1 skipped** in `13.13s`; `test_live_postgres_rls_policies` skipped because `TEST_DATABASE_URL` is unset and Docker/PostgreSQL are not running).
- Frontend (`frontend/`): `tsc --noEmit` (`0` errors), `vitest run` (**6 test files, 18 passed** in `33.47s`), `vite build` (`2239 modules transformed`, clean chunked bundle in `9.96s`), `playwright test --list` (`4 tests in 2 files` listed; headless Chromium binary not installed locally).

---

## Executive Assessment

**Verdict:** **Pass with documented limitations**

All Critical and High code-level defects discovered during this audit (`P2-AUD-01` through `P2-AUD-04`, plus Medium `P2-AUD-05`) have been remediated and verified with regression tests. However, Phase 2 is **not** production-ready until the external infrastructure gates (`P2-AUD-06` live PostgreSQL RLS + `EXPLAIN ANALYZE`, live Supabase Storage bucket tests, and `P2-AUD-07` headless Chromium Playwright + Redis rate limiting) are executed in a provisioned database/staging environment.

---

## Audit Findings

### `P2-AUD-01` — Active Policy Truncation by Historical Policies & Count-vs-Summary Mismatch
- **Severity:** High
- **Affected component:** `backend/app/modules/dashboard/repository.py` (`list_customer_policies_with_vehicles`), `backend/app/modules/dashboard/service.py` (`DashboardService.get_dashboard`)
- **Evidence:** `list_customer_policies_with_vehicles` previously sorted strictly by `effective_to ASC LIMIT 25`, placing oldest expired policies first. `DashboardService.get_dashboard` also allowed `effective_to IS NULL` and unverified/expired `expiring_soon`/`pending_verification` policies into `active_policies` via `or p.status in ("expiring_soon", "pending_verification")` while SQL `active_policy_count` excluded them.
- **Reproduction steps:** Insert 28 expired policies (`effective_to` in the past) and 2 active verified policies (`effective_to` in the future), plus 1 expired `expiring_soon` policy, then call `GET /api/v1/customer/dashboard`.
- **Expected behaviour:** `active_policies` always prioritizes live authorized policies ahead of expired history and aligns 1-to-1 with `statistics.active_policy_count` (excluding expired/demo/unverified policies).
- **Actual behaviour (before fix):** Active policies beyond row 25 could be truncated behind expired records, and `expiring_soon` policies with past `effective_to` appeared in `active_policies` despite `active_policy_count` excluding them.
- **Risk:** Customers with long policy histories could see `Active Policies: 2` paired with an empty summary list, or expired policies misrepresented as active.
- **Recommended correction:** Prioritize `active` and `expiring_soon` statuses ahead of `pending_verification` and `expired`/`cancelled` in `list_customer_policies_with_vehicles` (`limit=50`), normalize naive datetimes to UTC, and align `is_active_window` 1-to-1 with `get_aggregated_statistics`.
- **Verification test:** `backend/tests/test_dashboard_and_notifications.py::test_historical_expired_policies_do_not_truncate_active_policies`
- **Resolution status:** **Fixed & Verified**

### `P2-AUD-02` — Missing API Request Timeout (`AbortController`) & Mid-Session `401` Expiry Cleanup
- **Severity:** High
- **Affected component:** `frontend/src/lib/api.ts` (`apiRequest`, `registerUnauthorizedHandler`), `frontend/src/contexts/AuthContext.tsx`
- **Evidence:** `apiRequest` called `fetch()` without an `AbortController` timeout and did not trigger session/cache cleanup when `/customer/dashboard` or `/customer/profile` returned `401` after mid-session token expiry or revocation.
- **Reproduction steps:** Stall `/customer/dashboard` past normal latency or revoke session tokens mid-session and call `GET /customer/dashboard` returning `401 TOKEN_EXPIRED`.
- **Expected behaviour:** Stalled requests fail cleanly with `TIMEOUT_ERROR` (`408`) enabling UI Retry; `401` invokes local sign-out and clears `QueryClient` + `sessionStorage` caches so `ProtectedRoute` redirects to `/login`.
- **Actual behaviour (before fix):** Requests could hang indefinitely without timeout recovery, and expired mid-session tokens left stale dashboard state mounted until manual reload.
- **Risk:** Shared-device cache retention after revocation and frozen loading skeletons on stalled mobile networks.
- **Recommended correction:** Enforce default `15_000ms` `AbortController` timeout inside `apiRequest` (`TIMEOUT_ERROR` `408`) and register an unauthorized callback from `AuthProvider` on `401` responses.
- **Verification test:** `frontend/src/test/api-client.test.ts` (`throws TIMEOUT_ERROR (408) cleanly...`, `invokes unauthorized handler on 401 session expiry`)
- **Resolution status:** **Fixed & Verified**

### `P2-AUD-03` — Concurrent Avatar `/complete` Race Condition, Global Pillow Limit Mutation & Orphan Cleanup
- **Severity:** High
- **Affected component:** `backend/app/modules/customers/avatar_service.py` (`validate_and_sanitize_avatar_bytes`, `create_upload_url`, `complete_upload`)
- **Evidence:** (1) `complete_upload` checked `row.status == "upload_pending"` via ORM read without an atomic conditional `UPDATE ... WHERE status = 'upload_pending'`. (2) `Image.MAX_IMAGE_PIXELS` was mutated globally per request inside `validate_and_sanitize_avatar_bytes`. (3) Expired `upload_pending` sessions marked `expired` in `create_upload_url` left abandoned files in quarantine storage.
- **Reproduction steps:** Send concurrent `POST /customer/profile/avatar/complete` requests with the same `upload_id`, or abandon an uploaded image in `quarantine/` past `expires_at` and start a new upload.
- **Expected behaviour:** Only one `/complete` succeeds (`rowcount == 1`); duplicate/concurrent calls receive `409 UPLOAD_SESSION_CONSUMED`; Pillow pixel limit stays thread-safe at module startup; expired orphaned storage objects are deleted.
- **Actual behaviour (before fix):** Parallel requests could write duplicate activity logs and overwrite metadata twice; expired quarantine objects lingered on storage.
- **Risk:** Race-condition state duplication, thread-unsafe global image limits, and orphaned object accumulation.
- **Recommended correction:** Use atomic conditional `UPDATE AvatarUploadSession SET status='verified' WHERE id=:id AND customer_id=:uid AND status='upload_pending'`, set `Image.MAX_IMAGE_PIXELS = 4096 * 4096` once at module load, and delete storage objects when expiring pending sessions.
- **Verification test:** `backend/tests/test_profile_and_avatar.py::test_avatar_upload_lifecycle_replacement_deletion_and_security_rejections` (section 7: replay/concurrent complete `409` & expired orphan file deletion)
- **Resolution status:** **Fixed & Verified**

### `P2-AUD-04` — Concurrent Profile Edit Lost-Update & Dashboard Activity Cursor Drift
- **Severity:** High
- **Affected component:** `backend/app/modules/customers/schemas.py`, `backend/app/modules/customers/service.py`, `backend/app/modules/dashboard/schemas.py`, `backend/app/modules/dashboard/service.py`, `frontend/src/components/profile/ProfileForm.tsx`, `frontend/src/pages/DashboardPage.tsx`
- **Evidence:** `PATCH /customer/profile` had no optimistic concurrency check across concurrent tabs, and `DashboardPage.loadMoreActivities()` re-requested page 1 of `/customer/activities?limit=8` to obtain a cursor instead of receiving the cursor from `/customer/dashboard`.
- **Reproduction steps:** Open `/profile` in two tabs, save Tab A, then submit older data from Tab B; or insert new activities between loading `/dashboard` and clicking `Load More Activity`.
- **Expected behaviour:** Stale profile updates return `409 PROFILE_CONFLICT` when `expected_updated_at` mismatches; `/customer/dashboard` supplies `recent_activities_next_cursor` & `recent_activities_has_more` and deduplicates appended activity rows.
- **Actual behaviour (before fix):** Tab B silently overwrote Tab A edits; `Load More Activity` could skip or duplicate entries if new events occurred meanwhile.
- **Risk:** Silent lost updates on customer contact/address records and inconsistent activity pagination.
- **Recommended correction:** Add `expected_updated_at` optimistic lock (`409 PROFILE_CONFLICT`) in `CustomerProfileUpdateRequest` + `ProfileForm`, and include `recent_activities_next_cursor` / `recent_activities_has_more` directly in `DashboardSummaryResponse`.
- **Verification test:** `backend/tests/test_profile_and_avatar.py::test_profile_optimistic_concurrency_conflict_and_optional_clear`, `frontend/src/test/dashboard-and-profile.test.tsx`
- **Resolution status:** **Fixed & Verified**

### `P2-AUD-05` — Optional Profile Field Clearing, Header Keyboard Escape & Error `aria-describedby`
- **Severity:** Medium
- **Affected component:** `frontend/src/components/profile/ProfileForm.tsx`, `frontend/src/components/dashboard/CustomerHeader.tsx`, `frontend/src/pages/DashboardPage.tsx`
- **Evidence:** (1) `ProfileForm` serialized empty `displayName`, `dateOfBirth`, and `addressLine2` as `undefined`, omitting them from `PATCH` JSON and preventing customers from clearing previously saved optional values. (2) Popovers/menus in `CustomerHeader` lacked `Escape` / outside-click handlers and `role="menuitem"`. (3) Required inputs lacked `aria-invalid` / `aria-describedby`.
- **Reproduction steps:** Clear a previously saved `address_line_2` value and submit, or press `Escape` while the header profile menu is open.
- **Expected behaviour:** Cleared optional fields send `null` to clear DB column; `Escape`/outside click closes header menus; invalid inputs expose `aria-invalid` and `aria-describedby`; ultra-long display names wrap cleanly (`break-words`).
- **Actual behaviour (before fix):** Cleared optional fields remained unchanged in DB; `Escape` left popovers open.
- **Risk:** Inability to erase optional PII (`date_of_birth`, `address_line_2`) and reduced keyboard/screen-reader accessibility.
- **Recommended correction:** Serialize cleared optional fields as `null`, wire `Escape`/mousedown listeners + `role="menuitem"` in `CustomerHeader`, and bind `aria-invalid`/`aria-describedby` in `ProfileForm`.
- **Verification test:** `backend/tests/test_profile_and_avatar.py::test_profile_optimistic_concurrency_conflict_and_optional_clear`, `frontend/src/test/dashboard-and-profile.test.tsx` (Escape key closes menu test)
- **Resolution status:** **Fixed & Verified**

### `P2-AUD-06` — Live PostgreSQL RLS Execution, Column Grants & `EXPLAIN ANALYZE` Query Plans Unverified Locally
- **Severity:** High
- **Affected component:** `backend/alembic/versions/20261130_0002_phase2_dashboard_profile_avatar.py`, `backend/tests/test_rls_policies.py::test_live_postgres_rls_policies`
- **Evidence:** While migration SQL structure, SQLite integration/IDOR, and SQL query count assertions (`<= 8` SQL queries via SQLAlchemy `before_cursor_execute`) passed, Docker and PostgreSQL (`localhost:5432`) are unavailable in this local workspace (`TEST_DATABASE_URL` unset), skipping live Postgres RLS enforcement and Postgres `EXPLAIN ANALYZE` verification.
- **Reproduction steps:** Run `pytest tests/test_rls_policies.py -v` without `TEST_DATABASE_URL`.
- **Expected behaviour:** Live PostgreSQL test executes `SET LOCAL ROLE anon/authenticated`, verifies cross-customer isolation across Phase 1 & Phase 2 tables, blocks `SELECT fraud_review_flagged FROM claims`, and verifies live `storage.objects` bucket RLS.
- **Actual behaviour:** `test_live_postgres_rls_policies` reports `SKIPPED` (`34 passed, 1 skipped`).
- **Risk:** Dialect-specific Postgres grant/policy regressions cannot be ruled out purely from SQLite + regex assertions.
- **Recommended correction:** Provision PostgreSQL 16/17 or Supabase project (`infra/docker-compose.yml`), run `alembic upgrade head`, execute `TEST_DATABASE_URL=... pytest tests/test_rls_policies.py -v`, and inspect `EXPLAIN ANALYZE` on dashboard aggregate & activity cursor queries.
- **Verification test:** `backend/tests/test_rls_policies.py::test_live_postgres_rls_policies` (extended to cover Phase 2 `notifications` & `claims` column protection; awaiting `TEST_DATABASE_URL`).
- **Resolution status:** **Unresolved — Local PostgreSQL Runtime Absent**

### `P2-AUD-07` — Live Headless Browser E2E, Responsive Rendering & Live Supabase Storage Bucket Pending
- **Severity:** Medium
- **Affected component:** `frontend/tests/e2e/auth-onboarding.spec.ts`, `frontend/tests/e2e/dashboard-and-profile.spec.ts`, `backend/app/modules/customers/storage.py` (`SupabaseAvatarStorage`)
- **Evidence:** Playwright discovered `4` tests across `2` files via `playwright.cmd test --list`, but Chromium browser binaries are absent locally. Live Supabase Storage (`customer-avatars` private bucket + signed URL generation) and multi-tab real browser navigation/resize/zoom flows were verified via mocked Vitest/RTL and `local_dev` FastAPI integration tests rather than live browser + live Supabase Storage.
- **Reproduction steps:** Attempt Playwright test execution without Chromium binary installed, or inspect `.env` for live Supabase service-role credentials.
- **Expected behaviour:** Headless Chromium tests complete full login -> dashboard -> profile edit -> avatar upload -> refresh persistence -> responsive mobile/tablet/desktop viewport & zoom checks against live staging backend + Supabase Storage.
- **Actual behaviour:** `vitest` (`18 passed` jsdom) and `vite build` pass; live Chromium E2E and `SupabaseAvatarStorage` network calls remain unexecuted.
- **Risk:** Real browser layout quirks (high zoom, dynamic mobile keyboards) or Supabase Storage API response schema nuances could surface in staging.
- **Recommended correction:** Run `npx playwright install chromium && npm run test:e2e` and verify live Supabase private bucket uploads (`AVATAR_STORAGE_BACKEND=supabase_storage`) before production sign-off.
- **Verification test:** `frontend/tests/e2e/dashboard-and-profile.spec.ts` + staging Playwright run.
- **Resolution status:** **Unresolved — Browser Binary & Live Supabase Project Absent**

---

## Reviews 1–7 Checklist Summary

1. **Dashboard Correctness (Review 1):** Verified single-query SQL aggregation in `DashboardRepository.get_aggregated_statistics`, `PENDING_CUSTOMER_CLAIM_STATUSES` state projection, distinct vehicle counting, demo/cancelled/expired exclusion, `Asia/Kolkata` boundary renewal classification, and customer-only `customer_activity_events`.
2. **Data Consistency (Review 2):** Verified optimistic concurrency (`expected_updated_at` -> `409 PROFILE_CONFLICT`), atomic avatar session claim (`409` on replay/concurrent complete), dashboard activity cursor handoff without skip/duplication, and `QueryClient` invalidation/user-scoped keys.
3. **Profile Security (Review 3):** Verified `extra="forbid"` rejects `role`, `account_status`, `email`, `phone_verified`, `avatar_path` with `422`, read-only email/phone status cards in UI, and `404` / `customer_id == principal.user_id` isolation.
4. **Avatar Security (Review 4):** Verified JPEG/PNG/WebP magic-byte + Pillow verification + EXIF stripping + dimension checks (`64–4096px`), SVG/traversal/MIME-spoof rejection, private `{user_id}/{uuid}.{ext}` object keys, short-lived signed URLs (`<= 300s`, `Cache-Control: private, no-store`), orphan expiration cleanup, and automatic initials fallback on image load failure. Live Supabase bucket test pending (`P2-AUD-07`).
5. **Authorization & RLS (Review 5):** Multi-customer API isolation verified across all endpoints via Pytest (`34 passed`); Phase 1 + Phase 2 SQL RLS & `claims` column restriction verified in migration inspection; live PostgreSQL execution pending `TEST_DATABASE_URL` (`P2-AUD-06`).
6. **UI & Accessibility (Review 6):** Verified empty, populated, partial failure, `408` timeout, `401` session expiry, offline banner, avatar upload rejection, `Escape`/outside-click popover close, `aria-invalid`/`aria-describedby`, `break-words`, and `<MotionConfig reducedMotion="user">` in code + Vitest (`18 passed`). Live Chromium viewport/zoom run pending (`P2-AUD-07`).
7. **Performance (Review 7):** Verified `<= 8` SQL queries per `GET /customer/dashboard` via SQLAlchemy event hook, composite/partial indexes in `20261130_0002`, active-first policy prioritization, cursor pagination (`next_cursor`), and Vite `manualChunks` splitting (`index` JS `386.24 kB`). Live Postgres `EXPLAIN ANALYZE` pending (`P2-AUD-06`).
