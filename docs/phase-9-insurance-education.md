# Phase 9 — Insurance Education & Policy Comparison

## Capabilities
- **Bilingual Glossary (`GET /api/v1/education/glossary`)**: Plain-language English (`en`) and Tamil (`ta`) explanations for motor insurance terms (`IDV`, `Zero Depreciation`, `NCB`, `Deductible`, `Third-Party Liability`, `Cashless Garage`, `Bima Bharosa`).
- **Accident Safety Guidance (`GET /api/v1/education/accident-guidance`)**: 3-step bilingual safety-first checklist.
- **Policy Comparison (`POST /api/v1/customer/education/policy-compare`)**: Compares 2–3 policies owned by the authenticated customer (`Policy.customer_id == principal.user_id`, `404` on foreign IDs) using verified `idv_paise`, `total_premium_paise`, deductibles, `ncb_percentage`, and `coverage_summary_json` add-ons.
