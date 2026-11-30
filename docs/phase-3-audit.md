# Phase 3 Independent QA, Insurance Data & Security Audit — AutoInsure AI

**Audit Scope:** Phase 3 Module A (`Vehicles & Document Vault`) & Module B (`Policies, Coverages, Documents, Renewals, Endorsements, Cancellations, Quotes & Proposals`)  
**Stop Boundary:** Audited strictly against Phase 3 code, database migrations, and automated tests. Phase 4 (Claim Submission & Tracking) was NOT started.

---

## Executive Assessment

**Overall Assessment:** **Pass with documented limitations**

All Phase 3 code, schema integrity, authorization boundaries, and state machines are locally verified and hardened across `ruff`, `mypy`, `pytest` (`41 passed, 1 skipped`), `tsc --noEmit`, `vitest` (`21 passed` across `7` files), `vite build`, and Alembic migration roundtrips (`20261130_0001` through `20261130_0004`). Seven Phase 3 defects discovered during this audit (`P3-AUD-01`–`P3-AUD-07`) were fixed directly and locked in with adversarial regression tests. Production readiness remains gated by unprovisioned external runtimes (`P3-AUD-08`, `P3-AUD-09`): live PostgreSQL RLS execution (`TEST_DATABASE_URL`), live Supabase Storage/OAuth/DLT SMS credentials, Playwright Chromium E2E execution, and contracted insurer/aggregator partner APIs.

---

## Review Coverage Summary (Reviews 1–8)

1. **Review 1 — Data Authenticity:** Customer-declared vehicles (`customer_declared`), uploaded RC files (`document_uploaded` -> `pending_verification`), sandbox quotes (`demonstration_sandbox`), and insurer-verified records (`verified_existing`/`partner_live`) remain cleanly separated. `SandboxFixtureInsuranceProviderAdapter` is blocked in `production`/`staging` startup config (`core/config.py`) and `demonstration_sandbox` quotes are now explicitly rejected from purchase proposals (`409 SANDBOX_QUOTE_NOT_PURCHASABLE`).
2. **Review 2 — Vehicle Security:** Cross-customer GET/PATCH/DELETE and document downloads return `404`; cross-customer registration/chassis collisions return generic anti-enumeration `409`; encrypted/hashed VIN, chassis, and engine columns never serialize in DTOs and are omitted from PostgreSQL `authenticated` SQL `SELECT` grants; archival locks now check both direct `Policy.vehicle_id` and `PolicyVehicleAssociation`.
3. **Review 3 — Policy & Association Integrity:** Filtered/sorted `/customer/policies` supports associated vehicles (`PolicyVehicleAssociation`) cleanly; expired/cancelled/already-renewed policies reject invalid renewals/endorsements (`409`); cancellations never prematurely mark `policies.status = 'cancelled'` or invent refunds.
4. **Review 4 — Document Security:** Magic bytes, MIME extension matching, path traversal blocking, `/Encrypt` full-file PDF scan, Pillow decompression pixel cap (`25_000_000`), required `Content-Type` header on local upload proxy, short-lived signed download URLs (`<= 300s`), header filename sanitization, and `409 DOCUMENT_RETENTION_LOCKED` checks verified.
5. **Review 5 — Policy Lifecycle & State Machines:** `RenewalRequest` idempotency replay via `Idempotency-Key` + `uq_renewal_requests_idempotency` fixed; `InsuranceProposal` replay & `converted_to_proposal` protection fixed; illegal transitions rejected cleanly (`409 INVALID_STATUS_TRANSITION`).
6. **Review 6 — Insurer Integration Integrity:** Production defaults strictly to `UnavailableInsuranceProviderAdapter` (`503 QUOTE_PROVIDER_UNAVAILABLE` / `PURCHASE_PARTNER_UNAVAILABLE`, `verification_unavailable` without fake status upgrades); credentials stay strictly server-side; sensitive identifiers stay out of structured logs.
7. **Review 7 — UI & Edge-Case Audit:** React pages expose honest empty, error, unavailable, `Information Not Supplied` (`unknown`), and sandbox badges; odometer validation, persisted workflow request histories on reload, expired/sandbox quote proposal blocking, and quote-compare error alerts fixed and tested.
8. **Review 8 — Database Performance & Integrity:** Foreign keys, `BigInteger` `paise` money precision, `UniqueConstraint`s (`uq_renewal_requests_idempotency`, `uq_insurance_proposals_idempotency`, `uq_policy_vehicle_assoc`, `uq_policy_coverages_code`), indexes (`ix_vehicles_active_chassis`, etc.), RLS policies across all 12 new customer tables, and forward Alembic migration `20261130_0004` verified via `test_alembic_upgrade_and_downgrade_sqlite`.

---

## Audit Findings Register

### `P3-AUD-01` — Association-Linked Vehicles Bypassed Archival Lock & Vehicle Policy Filter
- **Affected feature:** Vehicle archival guard (`DELETE /api/v1/customer/vehicles/{id}`) & Policy filtering (`GET /api/v1/customer/policies?vehicle_id=...`)
- **Severity:** High
- **Evidence:** `backend/app/modules/vehicles/repository.py` (`has_retention_obligations`) and `backend/app/modules/policies/repository.py` (`list_policies`) queried only `Policy.vehicle_id == vehicle_id`, omitting `PolicyVehicleAssociation`.
- **Reproduction steps:** Create Vehicle V1 and V2 for Customer A; create an active `Policy` with `Policy.vehicle_id = V1.id`; insert an active `PolicyVehicleAssociation(vehicle_id=V2.id, policy_id=policy.id)`; call `DELETE /api/v1/customer/vehicles/{V2.id}` and `GET /api/v1/customer/policies?vehicle_id={V2.id}`.
- **Expected behaviour:** Archival of `V2` fails `409 VEHICLE_RETENTION_LOCKED`, and policy filter by `V2` returns the associated policy.
- **Actual behaviour:** Prior to fix, `V2` archived cleanly (`200`) despite active coverage association, and `GET /policies?vehicle_id={V2.id}` returned `0` items.
- **Data integrity impact:** Loss of referential history for active multi-vehicle / associated policies.
- **Security impact:** Customers could hide active insured vehicle records prior to claim submission or compliance checks.
- **Recommended fix:** Query both `Policy.vehicle_id` and active `PolicyVehicleAssociation` rows in `has_retention_obligations` and `PolicyRepository.list_policies`.
- **Test requirement:** `test_phase3_audit_chassis_collision_association_retention_late_encrypt_and_verify_lock` & `test_phase3_audit_renewal_idempotency_expired_guards_and_state_machines`.
- **Status:** **Fixed & Verified**

### `P3-AUD-02` — Missing Chassis Collision Check, Commercial Identifier Wipe on `PATCH`, & Verified Vehicle Downgrade
- **Affected feature:** Vehicle Registration, Edit & Verification Requests (`/api/v1/customer/vehicles/*`)
- **Severity:** High
- **Evidence:** `backend/app/modules/vehicles/service.py` checked active uniqueness only on `registration_number` (omitting `chassis_hash`), allowed `PATCH` to set `chassis_number = null` on commercial vehicles, lacked `purchase_date <= today` check on `VehicleUpdateRequest`, and allowed `POST /verification-requests` to overwrite already `verified` vehicles to `verification_unavailable`.
- **Reproduction steps:** (a) Customer B creates a vehicle with Customer A's `chassis_number`; (b) Customer A calls `PATCH` setting `chassis_number: null` on a `commercial_htv` vehicle; (c) Customer A calls `POST /verification-requests` on a `verified` vehicle while adapter is `unavailable`.
- **Expected behaviour:** (a) `409 VEHICLE_CHASSIS_CONFLICT` with generic message; (b) `422 COMMERCIAL_IDENTIFIER_REQUIRED`; (c) `409 VEHICLE_ALREADY_VERIFIED` preserving verified state.
- **Actual behaviour:** All three succeeded prior to remediation.
- **Data integrity impact:** Duplicate chassis across customer accounts and silent erasure of verified vehicle provenance.
- **Security impact:** Commercial compliance bypass and verification downgrade DoS.
- **Recommended fix:** Enforce `find_active_by_chassis_hash` uniqueness, preserve commercial identifiers on `PATCH`, validate `purchase_date` in `VehicleUpdateRequest`, and block `request_vehicle_verification` when `verification_status in VERIFIED_VEHICLE_STATES`.
- **Test requirement:** `test_phase3_audit_chassis_collision_association_retention_late_encrypt_and_verify_lock`.
- **Status:** **Fixed & Verified**

### `P3-AUD-03` — Renewal `Idempotency-Key` Ignored on Replay & Missing DB Uniqueness Constraint
- **Affected feature:** Policy Renewal Requests (`POST /api/v1/customer/policies/{policy_id}/renewal-requests`)
- **Severity:** High
- **Evidence:** `backend/app/modules/policies/service.py` persisted `idempotency_key` on `RenewalRequest` without querying for prior matching `(customer_id, policy_id, idempotency_key)` rows or constraining it in `models.py` / Alembic.
- **Reproduction steps:** Send `POST /api/v1/customer/policies/{id}/renewal-requests` twice with identical header `Idempotency-Key: ren-idem-key-1`.
- **Expected behaviour:** Second call replays and returns the existing `RenewalRequestResponse` (`201`) safely without creating duplicate rows or failing.
- **Actual behaviour:** Prior to fix, second retry hit `existing_open` and returned `409 RENEWAL_ALREADY_PENDING`.
- **Data integrity impact:** Retried requests after transient gateway timeouts failed falsely instead of recovering cleanly.
- **Security impact:** Weakened replay consistency in transaction workflows.
- **Recommended fix:** Query matching `(customer_id, policy_id, idempotency_key)` first cleanly and add `uq_renewal_requests_idempotency` in forward migration `20261130_0004`.
- **Test requirement:** `test_phase3_audit_renewal_idempotency_expired_guards_and_state_machines`.
- **Status:** **Fixed & Verified**

### `P3-AUD-04` — Sandbox Quotes Not Rejected from Binding Proposals & Duplicate Proposal Retry Gap
- **Affected feature:** Purchase Proposals (`POST /api/v1/customer/proposals`)
- **Severity:** High
- **Evidence:** `backend/app/modules/policies/service.py` (`create_proposal`) did not block `quote.source_type == "demonstration_sandbox"`, did not check `quote.quote_status == "converted_to_proposal"`, and did not replay matching `idempotency_key` rows before hitting `uq_insurance_proposals_idempotency`.
- **Reproduction steps:** Request quotes in `sandbox_fixture` mode and call `POST /api/v1/customer/proposals` with the sandbox `quote_id`; or retry proposal creation with identical `idempotency_key`.
- **Expected behaviour:** Sandbox quotes reject with `409 SANDBOX_QUOTE_NOT_PURCHASABLE`; duplicate `idempotency_key` replays cleanly; already-converted quotes return `409 QUOTE_ALREADY_CONVERTED`.
- **Actual behaviour:** Prior to fix, sandbox validation relied solely on `caps.policy_purchase == False` (`503`), and replay risked an unhandled `IntegrityError`.
- **Data integrity impact:** Risk of converting test fixture quotes or double-converting quotes if a partner flag changed.
- **Security impact:** Non-binding demo pricing could reach checkout flow.
- **Recommended fix:** Enforce `source_type != 'demonstration_sandbox'`, idempotent lookup, `quote_status` guard, and `IntegrityError` handling.
- **Test requirement:** `test_quotes_unavailable_by_default_and_sandbox_comparison_proposal_guards` & `test_phase3_audit_renewal_idempotency_expired_guards_and_state_machines`.
- **Status:** **Fixed & Verified**

### `P3-AUD-05` — PDF `/Encrypt` Tail Scan Bypass, Unbounded Pillow Pixels, & Missing Upload Header MIME Enforcement
- **Affected feature:** Vehicle/Policy Document Vault (`document_storage.py`, `vehicles/service.py`, `vehicles/router.py`, `policies/router.py`)
- **Severity:** High
- **Evidence:** `validate_document_bytes` only inspected `raw_bytes[:65536]` for `b"/Encrypt"` and opened image documents without clamping `Image.MAX_IMAGE_PIXELS`; `handle_local_doc_upload` skipped `Content-Type` comparison when header was empty; signed file `Content-Disposition` reused raw `original_filename`.
- **Reproduction steps:** Upload a 70 KB valid PDF with `/Encrypt 9 0 R` at offset `> 65536`, or send `PUT /vehicles/documents/storage-upload/{id}` omitting `Content-Type`.
- **Expected behaviour:** Encrypted PDFs rejected `422 ENCRYPTED_PDF_REJECTED` regardless of trailer offset; oversized pixel images rejected `422`; empty `Content-Type` rejected `415 MIME_MISMATCH`.
- **Actual behaviour:** Late `/Encrypt` markers and empty `Content-Type` headers bypassed validation prior to fix.
- **Data integrity impact:** Password-locked unreadable RC PDFs could pass upload verification.
- **Security impact:** Decompression bomb risk on images and header-bypass risk on local dev upload proxy.
- **Recommended fix:** Scan full bounded buffer for `b"/Encrypt"`, clamp `MAX_DOC_IMAGE_PIXELS = 25_000_000`, require non-empty exact `Content-Type`, and apply `sanitize_header_filename` in `Content-Disposition`.
- **Test requirement:** `test_phase3_audit_chassis_collision_association_retention_late_encrypt_and_verify_lock`.
- **Status:** **Fixed & Verified**

### `P3-AUD-06` — Policy Workflow Rate Limits, Expired Policy Endorsement Guard, & UI State Completeness
- **Affected feature:** Endorsement/Cancellation/Proposal routes & React UI (`VehicleDetailPage.tsx`, `PolicyDetailPage.tsx`, `QuoteComparePage.tsx`)
- **Severity:** Medium
- **Evidence:** (a) Endorsements were accepted on `expired` policies and `supporting_document_refs` lists lacked max-length caps; (b) `/change-requests`, `/cancellation-requests`, and `/proposals` lacked Redis/in-memory `rate_limiter` throttles; (c) React `PolicyDetailPage` did not display persisted `change_requests`/`cancellation_requests` on reload, `VehicleDetailPage` omitted client odometer bounds, and `QuoteComparePage` left expired/sandbox proposal buttons clickable without comparison error alerts.
- **Reproduction steps:** Submit negative odometer in `VehicleDetailPage`, render an expired quote in `QuoteComparePage`, or submit endorsement on `expired` policy.
- **Expected behaviour:** Expired policy rejects endorsement (`409 POLICY_EXPIRED`), workflow endpoints rate-limited, UI renders persisted workflow lists, client rejects negative odometer, and expired/sandbox quote buttons stay disabled with clear labels.
- **Actual behaviour:** Endorsements succeeded on expired policies and expired quote buttons stayed clickable until server rejection.
- **Data integrity impact:** Confusing post-expiry endorsement noise and stale UI awareness across reloads.
- **Security impact:** Unthrottled workflow spam vectors.
- **Recommended fix:** Enforce `POLICY_EXPIRED`, `max_length=10` refs, `rate_limiter` calls, UI odometer validation, persisted workflow queries, and quote expiry/sandbox UI controls.
- **Test requirement:** `test_phase3_audit_renewal_idempotency_expired_guards_and_state_machines` & `vehicles-and-policies.test.tsx`.
- **Status:** **Fixed & Verified**

### `P3-AUD-07` — Missing Schema Indexes & Uniqueness Constraints Resolved via Forward Migration `0004`
- **Affected feature:** PostgreSQL/SQLite Schema (`20261130_0004_phase3_audit_hardening.py`)
- **Severity:** Medium
- **Evidence:** `renewal_requests` lacked `uq_renewal_requests_idempotency`; `vehicles` lacked `ix_vehicles_active_chassis` for O(1) duplicate chassis lookup; `policy_documents` lacked `sha256_checksum`.
- **Reproduction steps:** Inspect migration `20261130_0003`.
- **Expected behaviour:** Forward migration adds constraint, index, and column cleanly with full downgrade parity.
- **Actual behaviour:** Fixed via `20261130_0004_phase3_audit_hardening.py` and verified through full Alembic roundtrip.
- **Data integrity impact:** Enforces idempotency at DB level even under concurrency.
- **Security impact:** Prevents TOCTOU duplicate renewal insertions.
- **Recommended fix:** Applied in `20261130_0004_phase3_audit_hardening.py` + `insurance/models.py`.
- **Test requirement:** `test_alembic_upgrade_and_downgrade_sqlite`.
- **Status:** **Fixed & Verified**

### `P3-AUD-08` — Live PostgreSQL RLS Execution & Live Supabase Storage Buckets Pending External Runtime
- **Affected feature:** Database RLS enforcement, column-level `vehicles`/`claims` grants, & Supabase Storage (`customer-documents`)
- **Severity:** High (Release Blocker for Production)
- **Evidence:** `pytest -v` ran `test_rls_policies.py` migration SQL checks cleanly (`PASSED`), while `test_live_postgres_rls_policies` exited `SKIPPED` because `TEST_DATABASE_URL` (PostgreSQL 16 / Supabase) is not running locally.
- **Recommended fix:** Provision PostgreSQL 16 + Supabase Storage private buckets (`customer-avatars`, `customer-documents`) in CI/staging and execute `TEST_DATABASE_URL=... pytest tests/test_rls_policies.py -v` with 0 skips.
- **Status:** **Open (External Environment Gate)**

### `P3-AUD-09` — Contracted Insurer/Aggregator Partners & Live Chromium E2E Pending External Approvals
- **Affected feature:** Live RC verification, real-time motor quotes, online policy issuance/renewal/endorsement/cancellation APIs, and Chromium Playwright E2E execution
- **Severity:** High (Commercial / Runtime Dependency)
- **Evidence:** `INSURANCE_PROVIDER_MODE` defaults to `"unavailable"` returning honest `503` / `verification_unavailable` states (`UnavailableInsuranceProviderAdapter`); `playwright test --list` discovered 5 specs across 3 files, while Chromium browser binaries are absent locally.
- **Unavailable External Systems Explicitly Documented:**
  - Authorized VAHAN / Parivahan or insurer vehicle verification integration (`vehicle_validation`).
  - Contracted insurer/aggregator quoting, endorsement, cancellation, renewal, and policy issuance APIs (`Insurer` live partners + IRDAI distributor approval).
  - Live Razorpay payment checkout & HMAC webhook reconciliation (scheduled Phase 6).
  - Live TRAI DLT SMS OTP & Chromium Playwright runner in CI.
- **Status:** **Open (External Partner & CI Gate)**

---

## Verified Final Command Results (Post-Fix)

- **Backend Lint:** `python -m ruff check app tests alembic` -> `All checks passed!`
- **Backend Typecheck:** `python -m mypy app` -> `Success: no issues found in 49 source files`
- **Backend Tests:** `python -m pytest -v` -> **`41 passed, 1 skipped` in `12.62s`** (`test_live_postgres_rls_policies` skipped when `TEST_DATABASE_URL` unset)
- **Frontend Typecheck:** `tsc.cmd --noEmit` -> `0 errors`
- **Frontend Tests:** `vitest.cmd run --reporter=verbose` -> **`Test Files 7 passed (7)`, `Tests 21 passed (21)` in `29.77s`**
- **Frontend Production Build:** `vite.cmd build` -> `2245 modules transformed`, built cleanly in `8.54s`
- **Playwright Discovery:** `playwright.cmd test --list` -> `Total: 5 tests in 3 files`
