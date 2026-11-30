# Phase 9 — Privacy, Consent & Account Deletion

## Privacy & Consent Controls
- `GET /api/v1/customer/privacy/overview` returns `privacy_policy_version`, `terms_of_service_version`, `data_categories_collected`, latest `consent_records`, active deletion requests, and recent privacy requests.
- `POST /api/v1/customer/privacy/requests` supports `data_export` (excluding internal/fraud/reserve fields), `data_correction`, and `consent_withdrawal`.

## Account Deletion & Dependency Holds
- `POST /api/v1/customer/privacy/deletion-request` requires exact confirmation phrase `"DELETE MY ACCOUNT"`.
- Evaluates live blocking holds in `deletion_holds`: `active_policy`, `open_claim`, `pending_payment_or_refund`, and `open_grievance`.
- When holds exist, status is `on_hold`; when clear, `customer_profiles.account_status` transitions to `deletion_pending` and sessions are revoked. Financial and claim audit logs are never destructively deleted.
- `POST /api/v1/customer/privacy/deletion-request/{request_id}/cancel` cancels pending/on-hold requests and restores `account_status = 'active'`.
