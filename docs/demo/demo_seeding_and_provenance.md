# 14-Customer Synthetic Demo Seeding & Data Provenance

## 1. Overview
- **Manifest:** `backend/scripts/demo_manifest.json` (`DEMO-CUSTOMER-001` .. `DEMO-CUSTOMER-014`, deterministic `uuid5(NAMESPACE_URL, ...)` IDs, zero passwords).
- **Transformer:** `backend/scripts/demo_dataset_transformer.py`
- **Seeder:** `backend/scripts/seed_demo_data.py` (strictly blocked unless `APP_ENV=demo` AND `--confirm-seed`).

## 2. Dataset Provenance & Exclusions
- **Motor Fraud Benchmark:** `dataset/fraud_oracle.csv` (feature distributions only; excludes `PolicyNumber`).
- **Motor Severity Benchmark:** `dataset/insurance_claims.csv` (excludes `policy_number`, `injury_claim`, `property_claim`, `vehicle_claim` leakage columns; synthetic INR severity bands).
- **Actuarial Reserving:** `dataset/ppauto_pos.csv` / CAS triangles used strictly for macro aggregate summaries (never individual customer claims).
- **Excluded Files:** `Research_DUAs_Report_Q3_2026.xlsx`, `LDS_REQUEST_WORKSHEET_2026_11_12.xlsx` (governance files, excluded from all seeding/ML).
- **Notification & Payment Safety:** `NotificationPreference` disables external `email_enabled`, `sms_enabled`, and `whatsapp_enabled` (`in_app_enabled=True`); settlements use `sandbox_neft` / `PAY-DEMO-*` references only.

## 3. Running Locally (Dev/Demo Only)
```powershell
cd backend
$env:APP_ENV="demo"
.\.venv\Scripts\python.exe scripts\seed_demo_data.py --confirm-seed
```
To provision matching Supabase Auth identities in an isolated non-production environment, use `scripts/seed_demo_accounts.py --confirm-seed` with `ENABLE_DEMO_ACCOUNTS=true`.
