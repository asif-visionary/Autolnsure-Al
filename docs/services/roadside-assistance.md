# Roadside Assistance & Emergency Contacts (`M09`)

## Supported Services & Honest Dispatch
- Supports `towing`, `battery`, and `minor_repair` via `RoadsideAssistanceProvider`.
- By default (`roadside_provider_mode = "unavailable"`), `UnavailableRoadsideProvider` records genuine customer requests in `pending_dispatch` with `provider_reference = null` and `assignment = null`. No fake driver, vehicle, or ETA is ever generated.

## Policy Eligibility Evaluation
Before indicating policy coverage, `_evaluate_roadside_eligibility` inspects `Policy.verification_status`, `status == 'active'`, `effective_to`, and `coverage_summary_json.roadside_assist`, returning:
- `included_in_policy`
- `covered_subject_to_verification`
- `paid_service`
- `not_available`
- `eligibility_unknown`

## Safety, Privacy & Duplicate Guards
- `Idempotency-Key` is mandatory (`uq_roadside_customer_idem`), and active requests on the same vehicle block duplicates (`409 ROADSIDE_REQUEST_ACTIVE`).
- Coordinates are rounded to 3 decimal places (`~110m`) and contact phones are masked (`contact_phone_masked`).
- `GET /customer/emergency-contacts` displays `112` (India National Emergency) and `1073` (NHAI) with an explicit disclaimer that AutoInsure AI is not a substitute for emergency services.
