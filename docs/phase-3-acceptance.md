# Phase 3 Acceptance & Verification Report — AutoInsure AI
**Scope:** Module A (Vehicle Management & Document Vault) and Module B (Insurance Policy Portfolio, Coverage Details, Renewal/Endorsement/Cancellation Workflows, Quotations & Proposal Gate)  
**Target Tasks:** `T3-01`, `T3-02`, `T3-03` (`docs/tasks.md`)  
**Stop Boundary:** Phase 3 ends here. Phase 4 (Claim Submission & Tracking) has NOT started.

---

## 1. Summary of Implemented Architecture & Components

### Database Migration & Models
- **Migration:** `backend/alembic/versions/20261130_0003_phase3_vehicles_and_policies.py` (tested up/down/up on SQLite via `test_alembic_upgrade_and_downgrade_sqlite`).
- **Tables & Extensions:**
  - Extended `vehicles` (`display_registration_number`, `registration_state`, `body_type`, `engine_cc`, `transmission`, `odometer_km`, `purchase_date`, `estimated_value_paise`, `vin_masked`, `vin_encrypted`, `chassis_hash`, `chassis_encrypted`, `engine_hash`, `engine_encrypted`, `vehicle_description`, `vehicle_status`, `verification_source`, `ownership_declaration`, `archived_at`) and `policies` (`insurer_id`, `policy_number_masked`, `product_name`, `insurer_raw_status`, `verification_status`, `information_source`, `tax_paise`, `total_premium_paise`, `compulsory_deductible_paise`, `voluntary_deductible_paise`, `ncb_percentage`, `currency`, `insurer_contact_json`, `provider_reference`, `issue_date`, `verified_at`, `BigInteger` paise columns).
  - Created 13 Phase 3 tables in `backend/app/modules/insurance/models.py`: `insurers`, `vehicle_documents`, `vehicle_verification_records`, `policy_coverages`, `policy_addons`, `policy_exclusions`, `policy_documents`, `policy_vehicle_associations`, `renewal_requests`, `policy_change_requests`, `policy_cancellation_requests`, `insurance_quotes`, `insurance_proposals`.
  - Enabled PostgreSQL RLS (`customer_id = auth.uid()`) across all 12 customer-owned Phase 3 tables, revoked `vin_encrypted`/`chassis_encrypted`/`engine_encrypted` from authenticated `SELECT` grants on `vehicles`, and added private bucket `customer-documents` storage RLS policies (`(storage.foldername(name))[1] = auth.uid()::text`).

### Backend Modules
- **Core Config (`backend/app/core/config.py`):** Added `document_storage_backend`, `document_storage_bucket`, `document_local_storage_dir`, `document_max_bytes`, `document_signed_url_ttl_seconds` (`<= 300`), `document_signing_secret`, and `insurance_provider_mode` (`"unavailable" | "sandbox_fixture"`). Production/staging startup rejects `local_dev` storage and `sandbox_fixture` provider mode.
- **Insurance Domain Core (`backend/app/modules/insurance/`):**
  - `state_machines.py`: Deterministic Indian RTO/BH/Temp registration normalization, VIN normalization, identifier masking, and transition tables (`RENEWAL_TRANSITIONS`, `CHANGE_REQUEST_TRANSITIONS`, `CANCELLATION_TRANSITIONS`, `PURCHASE_TRANSITIONS`, `PERMITTED_POLICY_CHANGE_TYPES`).
  - `adapter.py`: `InsuranceProviderAdapter` protocol with `UnavailableInsuranceProviderAdapter` honest production default and local/test-only `SandboxFixtureInsuranceProviderAdapter`.
- **Vehicles & Document Vault (`backend/app/modules/vehicles/`):** Full customer vehicle CRUD, commercial VIN/chassis gate, cross-customer/duplicate conflict handling (`409` / `404`), verified identity field lock (`409 VERIFIED_FIELD_LOCKED`), active policy/claim archival guard (`409 VEHICLE_ARCHIVAL_BLOCKED`), quarantine-to-verified private upload/signed-download (`<= 300s`), SVG/spoofed/encrypted-PDF rejection, and retention-locked deletion guard (`409 DOCUMENT_RETENTION_LOCKED`).
- **Policies, Workflows & Quotes (`backend/app/modules/policies/`):** Filtered/sorted/paginated policy listing, structured coverage (`covered`, `not_covered`, `unavailable`, `unknown`, `not_applicable`), policy documents with short-lived signed URLs (`<= 300s`), `/policies/link-requests` alias, idempotent renewal requests, restricted endorsement requests, conservative cancellation requests (`refund_amount_paise = None`, `refund_status = "unavailable"`, never auto-cancels policy), and quote/compare/proposal routes (`503` honest unavailable state by default).
- **Dashboard Quick Actions (`backend/app/modules/dashboard/service.py`):** Enabled `/vehicles` and `/policies` quick-action shortcuts while preserving accurate phase availability on unimplemented Phases 4–9 routes.

### Frontend Portal (`frontend/src/`)
- Routes & Navigation (`App.tsx`, `AppShell.tsx`): Protected routes `/vehicles`, `/vehicles/:vehicleId`, `/policies`, `/policies/quotes`, and `/policies/:policyId`.
- Pages (`VehiclesPage.tsx`, `VehicleDetailPage.tsx`, `PoliciesPage.tsx`, `PolicyDetailPage.tsx`, `QuoteComparePage.tsx`): Zod-validated forms, client-side document upload pre-checks, explicit provenance/verification badges, distinguishing `Information Not Supplied` vs `Not Covered`, cross-product comparison warnings, and explicit provider-unavailable alerts when uncontracted.

---

## 2. Verified Command & Test Results (Observed Locally)

All checks below ran after the final code edit:

| Layer | Command | Observed Result |
| :--- | :--- | :--- |
| Backend Lint | `python -m ruff check app tests` | `All checks passed!` |
| Backend Types | `python -m mypy app` | `Success: no issues found in 49 source files` |
| Backend Tests | `python -m pytest -v` | `39 passed, 1 skipped` in `83.65s` (only `test_live_postgres_rls_policies` skipped without `TEST_DATABASE_URL`) |
| Frontend Types | `tsc.cmd --noEmit` | Exit `0` (0 errors) |
| Frontend Unit/UI | `vitest.cmd run --reporter=verbose` | `Test Files 7 passed (7)`, `Tests 20 passed (20)` in `80.51s` |
| Frontend Build | `vite.cmd build` | `2245 modules transformed`, built in `30.46s` |
| Frontend E2E Discovery | `playwright.cmd test --list` | `Total: 5 tests in 3 files` (`auth-onboarding.spec.ts`, `dashboard-and-profile.spec.ts`, `vehicles-and-policies.spec.ts`) |

---

## 3. Unresolved External Dependencies & Release Gates
Production readiness requires completing these external runtime checks (none are fabricated or bypassed locally):
1. **Live PostgreSQL RLS Execution:** Provision PostgreSQL / Supabase DB and set `TEST_DATABASE_URL` so `test_live_postgres_rls_policies` runs and verifies Phases 1–3 RLS, column grants (`claims`, `vehicles`), and storage policies directly against PostgreSQL 16.
2. **Live Supabase Services & Private Buckets:** Configure Supabase project, OAuth providers, SMTP, TRAI DLT SMS OTP, and private storage buckets (`customer-avatars`, `customer-documents`).
3. **Contracted Insurer / Aggregator Partners:** `INSURANCE_PROVIDER_MODE` defaults to `"unavailable"`. Live RC ownership verification, real-time quote generation, online renewals, endorsements, cancellations, and policy issuance remain disabled (`503`) until authorized external APIs are contracted and integrated.
4. **Live Browser E2E Suite:** Run `npx playwright install chromium` in CI/staging and execute the full Playwright suite across Phases 1–3.
