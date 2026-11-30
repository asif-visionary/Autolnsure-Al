# AutoInsure AI — Phase 7 Independent QA, Provider & Security Audit

**Audit Date:** 2026-11-30  
**Auditor Role:** Principal QA Architect, Motor Insurance Operations Reviewer, Location Privacy Specialist, Application Security Engineer, Service Integration Auditor & Database Integrity Specialist  
**Scope:**
- `backend/app/modules/services/*` (`models.py`, `state_machines.py`, `providers.py`, `schemas.py`, `repository.py`, `service.py`, `router.py`)
- `backend/alembic/versions/20261130_0009_phase7_services_and_support.py`
- `frontend/src/pages/RepairsPage.tsx`, `GaragesPage.tsx`, `RoadsidePage.tsx`, `SupportPage.tsx`, `frontend/src/components/services/*`
- `backend/tests/test_services_and_support.py`, `backend/tests/test_phase7_audit.py`, `frontend/src/test/services-and-support.test.tsx`

**Overall Release Assessment:** **PASS WITH DOCUMENTED LIMITATIONS**

---

## 1. Executive Summary & Findings Overview

| Severity | Found | Fixed & Verified | Documented Limitation |
|---|---|---|---|
| **Critical** | 0 | 0 | 0 |
| **High** | 5 (`P7-AUD-01`..`P7-AUD-05`) | 5 | 0 |
| **Medium** | 3 (`P7-AUD-06`..`P7-AUD-08`) | 3 | 0 |
| **Low / Ops** | 1 (`P7-AUD-09`) | 0 | 1 (N+1 list query optimization) |

---

## 2. Nine-Domain Review Summary

1. **Review 1 — Repair Data Integrity:** Repair jobs link to verified claims/vehicles/policies, separate claim/repair/estimate/approval/delivery state machines, preserve estimate versions, and isolate internal events (`customer_visible = true`). Fixed cross-repair estimate approval (`P7-AUD-01`), duplicate repair job creation, and silent negative net estimate clamping (`P7-AUD-05`).
2. **Review 2 — Surveyor Appointment Integrity:** Customer requests enter `requested` (never `confirmed`), duplicate active requests are blocked (`409`), past-due confirmed reschedules are blocked (`409`), and invalid IANA timezones are now rejected (`P7-AUD-07`).
3. **Review 3 — Garage Verification:** Directory entries track `data_source` and `last_verified_at`, distinguish `directory_listed` vs `business_verified` vs `network_affiliated` vs `cashless_verified` (time-bounded `[effective_from, effective_to]`), and now exclude `rejected` garages (`P7-AUD-06`).
4. **Review 4 — Location Privacy & Maps:** Browser GPS is optional with manual PIN/city fallback; roadside coordinates are rounded to 3 decimals (`~110m`); continuous tracking is absent. Fixed Nominatim outage crash and added `60/min` per-customer rate limit on `/customer/garages/nearby` (`P7-AUD-04`).
5. **Review 5 — Roadside Assistance:** Policy eligibility distinguishes `included_in_policy`, `covered_subject_to_verification`, `paid_service`, `not_available`, and `eligibility_unknown`; `Idempotency-Key` and active-vehicle guards prevent duplicates; `UnavailableRoadsideProvider` queues requests honestly in `pending_dispatch` without fake drivers/ETAs. Fixed deleted-vehicle acceptance (`P7-AUD-03`) and webhook secret/provider validation (`P7-AUD-08`).
6. **Review 6 — Support Ticket Security:** Cross-customer IDs return `404`; `internal_only` staff notes are filtered at both repository and PostgreSQL RLS layers; closed tickets block replies/attachments; infected attachments return `403`. Fixed un-uploaded/deleted documents and cross-ticket `message_id` linking (`P7-AUD-02`).
7. **Review 7 — Database & Workflow Integrity:** Migration `20261130_0009` enforces FKs, unique refs, `BigInteger` paise, UTC timestamps, `REVOKE ALL` on `service_integration_events`, and RLS on 13 customer tables. N+1 lookups on list endpoints documented (`P7-AUD-09`).
8. **Review 8 — Combined Failure Scenarios:** Covered Nominatim timeout fallback, webhook signature/unconfigured secret handling, expired cashless affiliation exclusion, premature delivery confirmation block, and infected/pending attachment rejection.
9. **Review 9 — Frontend & Accessibility:** Verified loading, empty, error, location-denied, map-unavailable, and responsive views in `RepairsPage`, `GaragesPage`, `RoadsidePage`, and `SupportPage` (`services-and-support.test.tsx`).

---

## 3. Detailed Findings Register

### `P7-AUD-01` — Cross-Repair Estimate Linking in Approval Endpoint
- **Severity:** High
- **Affected Feature:** Repair Approvals (`internal_update_approval` in `service.py`)
- **Evidence:** `payload.estimate_id` was persisted on `RepairApproval` without checking `RepairEstimate.repair_job_id == repair_id` or updating `estimate.estimate_status`.
- **Reproduction Steps:** Call `POST /internal/services/repairs/{repair_a}/approvals` with `estimate_id` belonging to `repair_b`.
- **Expected Behaviour:** Reject with `404 ESTIMATE_NOT_FOUND` and sync valid matching estimate status via `ESTIMATE_TRANSITIONS`.
- **Actual Behaviour (Pre-Fix):** Foreign `estimate_id` was linked across repair jobs.
- **Operational/Security Impact:** Cross-repair data corruption in authorization records.
- **Recommended Correction:** Added `get_repair_estimate_for_job(job.id, payload.estimate_id)` check and status transition.
- **Verification Test:** `test_p7_aud_01_and_05_repair_duplicate_negative_estimate_and_cross_repair_approval` (`backend/tests/test_phase7_audit.py`).
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-02` — Un-Uploaded / Deleted Documents & Cross-Ticket Message IDs in Support Attachments
- **Severity:** High
- **Affected Feature:** Support Ticket Attachments (`attach_document_to_ticket` in `service.py`, `get_document_for_customer` in `repository.py`)
- **Evidence:** `get_document_for_customer` omitted `deleted_at IS NULL` and `upload_status == "uploaded"`, and `payload.message_id` was not verified against `ticket_id`.
- **Reproduction Steps:** Attach an `upload_pending` or soft-deleted document, or pass a `message_id` from Ticket 2 while attaching to Ticket 1.
- **Expected Behaviour:** Reject `upload_pending` (`409 DOCUMENT_NOT_UPLOADED`), deleted docs (`404 DOCUMENT_NOT_FOUND`), and foreign `message_id` (`404 MESSAGE_NOT_FOUND`).
- **Actual Behaviour (Pre-Fix):** Attachment row created with un-uploaded/deleted doc or foreign message reference.
- **Operational/Security Impact:** Broken/orphaned attachment references in support workflows.
- **Recommended Correction:** Enforce `deleted_at IS NULL`, `upload_status == "uploaded"`, and `get_ticket_message_for_ticket`.
- **Verification Test:** `test_p7_aud_02_support_attachment_blocks_unuploaded_deleted_and_cross_ticket_msg`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-03` — Soft-Deleted Vehicles Accepted in Roadside Assistance Requests
- **Severity:** High
- **Affected Feature:** Roadside Assistance (`get_vehicle_for_customer` in `repository.py`)
- **Evidence:** Query checked `Vehicle.id` and `customer_id` without `Vehicle.deleted_at.is_(None)`.
- **Reproduction Steps:** Archive/soft-delete a vehicle (`deleted_at` set), then submit `POST /customer/roadside-assistance/requests` with its `vehicle_id`.
- **Expected Behaviour:** Reject archived vehicle with `404 VEHICLE_NOT_FOUND`.
- **Actual Behaviour (Pre-Fix):** Roadside request created for archived vehicle.
- **Operational/Security Impact:** Dispatching/queuing assistance for decommissioned customer vehicles.
- **Recommended Correction:** Add `Vehicle.deleted_at.is_(None)` filter.
- **Verification Test:** `test_p7_aud_03_deleted_vehicle_rejected_for_roadside`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-04` — Nominatim Outage Crash & Missing Rate Limit on Nearby Garage Endpoint
- **Severity:** High
- **Affected Feature:** Garage Locator & Geocoding (`NominatimGeocodingProvider` in `providers.py`, `search_nearby_garages` in `router.py`)
- **Evidence:** `geocode_postal_or_query` did not catch `httpx.HTTPError`/`AppError`, and `/customer/garages/nearby` had no per-customer rate limit.
- **Reproduction Steps:** Simulate Nominatim timeout during PIN-code search, or burst `> 60` requests/min to `/customer/garages/nearby`.
- **Expected Behaviour:** Geocoding outage degrades gracefully to `None` (DB search still succeeds); burst triggers `429 RATE_LIMIT_EXCEEDED`.
- **Actual Behaviour (Pre-Fix):** Unhandled exception crashed search; unlimited nearby coordinate queries permitted.
- **Operational/Security Impact:** Availability outage on external dependency failure and coordinate scraping risk.
- **Recommended Correction:** Wrap Nominatim call in `try/except Exception` returning `None`, and enforce `60 req / 60s` per customer on `/customer/garages/nearby`.
- **Verification Test:** `test_p7_aud_04_nominatim_outage_graceful_fallback_and_nearby_rate_limit`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-05` — Duplicate Active Repair Jobs & Silent Negative Net Estimate Clamping
- **Severity:** High
- **Affected Feature:** Internal Repair Job & Estimate Creation (`service.py`)
- **Evidence:** Multiple active `RepairJob`s could be created for one `claim_id`, and `discount > gross` silently clamped to `0`.
- **Reproduction Steps:** Call `POST /internal/services/repairs` twice for the same `claim_id`, or submit `discount_paise > parts + labour + tax`.
- **Expected Behaviour:** Reject duplicate active repair job (`409 REPAIR_JOB_ALREADY_EXISTS`) and negative net estimate (`422 INVALID_ESTIMATE_AMOUNT`).
- **Actual Behaviour (Pre-Fix):** Duplicate jobs created; negative net estimate saved as `0`.
- **Operational/Security Impact:** Conflicting repair timelines and silent financial estimate distortion.
- **Recommended Correction:** Check `get_active_repair_job_for_claim` and reject `discount_paise > gross_paise`.
- **Verification Test:** `test_p7_aud_01_and_05_repair_duplicate_negative_estimate_and_cross_repair_approval`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-06` — Rejected Garages Included in Directory Search
- **Severity:** Medium
- **Affected Feature:** Garage Directory (`list_garages` in `repository.py`)
- **Evidence:** Only `garage_status != "permanently_closed"` was filtered; `verification_status == "rejected"` was not excluded.
- **Recommended Correction:** Added `Garage.verification_status != "rejected"`.
- **Verification Test:** `test_p7_aud_06_07_08_rejected_garage_invalid_tz_and_unconfigured_webhook`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-07` — Unvalidated Surveyor Appointment Timezone Strings
- **Severity:** Medium
- **Affected Feature:** Surveyor Appointments (`service.py`)
- **Evidence:** Arbitrary strings accepted in `timezone` field.
- **Recommended Correction:** Validated via `zoneinfo.ZoneInfo` (`422 INVALID_TIMEZONE`).
- **Verification Test:** `test_p7_aud_06_07_08_rejected_garage_invalid_tz_and_unconfigured_webhook`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-08` — Unconfigured Provider Webhook Secret Returned `400` Instead of `503`
- **Severity:** Medium
- **Affected Feature:** Service Provider Webhooks (`process_provider_webhook` in `service.py`)
- **Evidence:** Arbitrary `{provider}` path accepted and empty secret returned `400 INVALID_WEBHOOK_SIGNATURE`.
- **Recommended Correction:** Allowlist `("roadside", "repair")` (`404`) and return `503 PROVIDER_WEBHOOK_UNAVAILABLE` when secret is empty.
- **Verification Test:** `test_p7_aud_06_07_08_rejected_garage_invalid_tz_and_unconfigured_webhook`.
- **Resolution Status:** **FIXED & VERIFIED**.

### `P7-AUD-09` — N+1 Queries on List Endpoints
- **Severity:** Low
- **Affected Feature:** `list_repairs` and `list_roadside_requests` in `service.py`
- **Evidence:** Loops over jobs/requests execute per-item queries for claim/vehicle/garage or latest assignment.
- **Recommended Correction:** Batch-load related rows in a future performance pass when per-customer counts grow.
- **Resolution Status:** **DOCUMENTED**.

---

## 4. Integration-Readiness Report

| Integration Area | Current Status | Evidence & Operational Readiness |
|---|---|---|
| **Garage Directory Availability** | **Database-Backed (No External Live Feed)** | `garage_directory_mode="database"` serves verified records persisted in `garages`. No external live garage feed is connected; directory returns honest empty state until populated by ops/partners. |
| **Verified Cashless Network Data** | **Schema & Guardrails Ready (Partner Feed Pending)** | `insurer_garage_networks` enforces `cashless_verified` + `[effective_from, effective_to]` + `verification_source`. Live insurer network sync is pending partner agreements. |
| **Surveyor Integration** | **Internal Ops Endpoints Ready (External Feed Pending)** | Customers can view assignments and request/reschedule appointments; confirmations require authorized staff/provider calls via `/internal/services/...`. |
| **Roadside Dispatch Integration** | **Unavailable (Honest Ops Queue)** | `roadside_provider_mode="unavailable"` uses `UnavailableRoadsideProvider`. Requests are persisted as `pending_dispatch` with zero fabricated driver/ETA data. Live dispatch partner integration is **not** operational. |
| **Map / Geocoding Availability** | **OSM Tiles Configured / Geocoding Off by Default** | `map_tile_provider_mode="openstreetmap"` provides tile metadata with attribution; `geocoding_provider_mode="unavailable"` by default (bounded Nominatim adapter available with `try/except` fallback). |
| **Support Staff Operational Readiness** | **API & Visibility Isolation Ready (Admin UI Pending)** | Customer portal + internal staff reply endpoints (`internal_only` vs `customer_visible`) and attachment guards are verified; dedicated internal staff console UI is out of Phase 7 customer scope. |

---

## 5. Evidence-Based Release Assessment

**Verdict: PASS WITH DOCUMENTED LIMITATIONS**

- Automated platform workflows, state machines, ownership/IDOR isolation, visibility boundaries, rate limits, and UI states are verified (`143 passed, 1 skipped` backend pytest; `ruff` clean; `mypy` 92 source files clean; `33 passed` frontend Vitest; `vite build` 2262 modules clean).
- **Live external roadside dispatch, live insurer garage-network feeds, live surveyor partner feeds, and live PostgreSQL RLS execution (`TEST_DATABASE_URL`) are NOT operational** and remain deployment/partner-contract gates.
