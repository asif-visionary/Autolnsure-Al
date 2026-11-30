# Phase 9 — Privacy, Consent & Account Deletion

## Privacy & Consent
- `GET /api/v1/customer/privacy/overview` surfaces current policy/terms versions, data categories collected, latest `consent_records`, active deletion requests, and recent privacy requests.
- `POST /api/v1/customer/privacy/requests` supports `data_export` (customer-safe projection excluding staff/fraud/reserve fields), `data_correction`, and `consent_withdrawal`.

## Account Deletion & Dependency Holds
- `POST /api/v1/customer/privacy/deletion-request` requires exact phrase `"DELETE MY ACCOUNT"`.
- Evaluates real blocking holds in `deletion_holds`:
  - `active_policy` (`active`, `pending_renewal`, `grace_period`)
  - `open_claim` (`customer_status` not in `closed`, `rejected`, `settled`)
  - `pending_payment_or_refund` (`created`/`pending`/`authorized` payments or `requested`/`processing` refunds)
  - `open_grievance` (`status` not in `resolved`, `closed`)
- When holds exist, request status is `on_hold`; when no holds exist, `customer_profiles.account_status` moves to `deletion_pending` and sessions are revoked. Financial and claim audit history is never destructively erased.
- `POST /api/v1/customer/privacy/deletion-request/{request_id}/cancel` cancels pending/on-hold requests and restores `account_status = 'active'`.
