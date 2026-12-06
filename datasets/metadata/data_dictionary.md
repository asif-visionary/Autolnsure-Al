# AutoInsure AI — Dataset Data Dictionary

**Audit Date:** 2026-12-06  
**Source Directory Observed:** `dataset/` (20 files total: 18 CSV, 2 XLSX)  
**Catalog Reference:** [dataset_catalog.json](file:///c:/Users/Mohamed%20Asif/OneDrive/Desktop/Basic_Projects/AutoInsure%20AI/datasets/metadata/dataset_catalog.json)

---

## 1. Motor Insurance & Fraud Datasets

### `dataset/fraud_oracle.csv` (15,420 rows × 33 columns)
- **Provenance:** Public vehicle insurance fraud benchmark dataset (accident years 1994–1996).
- **Primary Target:** `FraudFound_P` (`int64`: `0` = No fraud, `1` = Fraud).
- **Key Identifiers & Temporal Fields:** `PolicyNumber` (`int64`), `RepNumber` (`int64`), `Year` (`int64`: 1994–1996), `Month`, `WeekOfMonth`, `DayOfWeek`, `DayOfWeekClaimed`, `MonthClaimed`, `WeekOfMonthClaimed`.
- **Vehicle & Policy Attributes:** `Make`, `VehicleCategory`, `VehiclePrice`, `PolicyType`, `BasePolicy`, `Deductible`, `AgeOfVehicle`, `NumberOfCars`, `AgentType`.
- **Claim & Driver Attributes:** `AccidentArea`, `Fault`, `Sex`, `MaritalStatus`, `Age`, `DriverRating`, `Days_Policy_Accident`, `Days_Policy_Claim`, `PastNumberOfClaims`, `AgeOfPolicyHolder`, `PoliceReportFiled`, `WitnessPresent`, `NumberOfSuppliments`, `AddressChange_Claim`.

### `dataset/insurance_claims.csv` (1,000 rows × 40 columns)
- **Provenance:** Public auto insurance claims dataset (incident dates `2015-01-01` to `2015-03-01`; policy bind dates `1990-01-08` to `2015-02-22`).
- **Targets:**
  - `fraud_reported` (`str`: `'Y'` / `'N'`) — Fraud classification target.
  - `total_claim_amount` (`int64`) — Claim severity regression target (`total_claim_amount = injury_claim + property_claim + vehicle_claim`).
- **Policy & Insured Fields:** `months_as_customer`, `age`, `policy_number`, `policy_bind_date`, `policy_state`, `policy_csl`, `policy_deductable`, `policy_annual_premium`, `umbrella_limit`, `insured_zip`, `insured_sex`, `insured_education_level`, `insured_occupation`, `insured_hobbies`, `insured_relationship`, `capital-gains`, `capital-loss`.
- **Incident & Claim Fields:** `incident_date`, `incident_type`, `collision_type`, `incident_severity`, `authorities_contacted`, `incident_state`, `incident_city`, `incident_location`, `incident_hour_of_the_day`, `number_of_vehicles_involved`, `property_damage`, `bodily_injuries`, `witnesses`, `police_report_available`, `injury_claim`, `property_claim`, `vehicle_claim`, `auto_make`, `auto_model`, `auto_year`.
- **Artifact Column:** `_c39` (`float64`, 100% null across all 1,000 rows).

---

## 2. Health Insurance Fraud & Claims Datasets (4 Relational Tables)

- **Provenance:** Medicare Healthcare Provider Fraud Detection benchmark.

### `dataset/Train.csv` (5,410 rows × 2 columns)
- **Primary Key:** `Provider` (`str`, 5,410 unique providers).
- **Target Label:** `PotentialFraud` (`str`: `'Yes'` = 506, `'No'` = 4,904) — **Provider-level** label.

### `dataset/Train_Beneficiarydata.csv` (138,556 rows × 25 columns)
- **Primary Key:** `BeneID` (`str`, 138,556 unique beneficiaries).
- **Demographics & Coverage:** `DOB`, `DOD` (null for 137,135 living beneficiaries), `Gender`, `Race`, `RenalDiseaseIndicator`, `State`, `County`, `NoOfMonths_PartACov` (0–12), `NoOfMonths_PartBCov` (0–12).
- **Chronic Condition Flags (11):** `ChronicCond_Alzheimer`, `ChronicCond_Heartfailure`, `ChronicCond_KidneyDisease`, `ChronicCond_Cancer`, `ChronicCond_ObstrPulmonary`, `ChronicCond_Depression`, `ChronicCond_Diabetes`, `ChronicCond_IschemicHeart`, `ChronicCond_Osteoporasis`, `ChronicCond_rheumatoidarthritis`, `ChronicCond_stroke`.
- **Annual Totals:** `IPAnnualReimbursementAmt`, `IPAnnualDeductibleAmt`, `OPAnnualReimbursementAmt`, `OPAnnualDeductibleAmt`.

### `dataset/Train_Inpatientdata.csv` (40,474 rows × 30 columns)
- **Primary Key:** `ClaimID` (`str`, 40,474 unique).
- **Foreign Keys:** `BeneID` → `Train_Beneficiarydata.csv`, `Provider` → `Train.csv`.
- **Dates:** `ClaimStartDt`, `ClaimEndDt`, `AdmissionDt`, `DischargeDt` (`2008-11-27` to `2009-12-31`).
- **Financials:** `InscClaimAmtReimbursed` (`int64`), `DeductibleAmtPaid` (`float64`, 899 missing).
- **Clinical & Physician:** `AttendingPhysician`, `OperatingPhysician`, `OtherPhysician`, `ClmAdmitDiagnosisCode`, `DiagnosisGroupCode`, `ClmDiagnosisCode_1`..`ClmDiagnosisCode_10`, `ClmProcedureCode_1`..`ClmProcedureCode_6`.

### `dataset/Train_Outpatientdata.csv` (517,737 rows × 27 columns)
- **Primary Key:** `ClaimID` (`str`, 517,737 unique; 0 overlap with Inpatient `ClaimID`s).
- **Foreign Keys:** `BeneID` → `Train_Beneficiarydata.csv`, `Provider` → `Train.csv`.
- **Dates:** `ClaimStartDt` (`2008-12-12` to `2009-12-31`), `ClaimEndDt` (`2008-12-28` to `2009-12-31`).
- **Financials:** `InscClaimAmtReimbursed` (`int64`), `DeductibleAmtPaid` (`int64`).
- **Clinical & Physician:** Same physician, diagnosis (`1..10`), and procedure (`1..6`) columns as Inpatient, without `AdmissionDt`, `DischargeDt`, or `DiagnosisGroupCode`.

---

## 3. Aggregate Loss Reserving Triangles (CAS Schedule P, 12 Files)

All 12 files contain **13 columns** at `(GRCODE, AccidentYear, DevelopmentYear)` **insurer-year-lag aggregate** granularity (not individual claim records):

- **Shared Identifiers & Time:** `GRCODE` (NAIC group code), `GRNAME` (insurer group name), `AccidentYear`, `DevelopmentYear`, `DevelopmentLag`, `Single` (single/group indicator).
- **1988–1997 Cohorts** (`*_pos.csv`, `AccidentYear` 1988–1997, `DevelopmentYear` 1988–2006) use line suffixes (`_B` Private Passenger Auto, `_C` Commercial Auto, `_D` Workers Comp, `_F2` Medical Malpractice, `_R1` Product Liability, `_h1` Other Liability):
  - `IncurLoss_*`, `CumPaidLoss_*`, `BulkLoss_*`, `EarnedPremDIR_*`, `EarnedPremCeded_*`, `EarnedPremNet_*`, `PostedReserve97_*`.
- **1998–2007 Cohorts** (`*_pos_98-07.csv` / `ppauto_pos98-07 (1).csv`, `AccidentYear` 1998–2007, `DevelopmentYear` 1998–2016) use standardized names:
  - `IncurredLosses`, `CumPaidLoss`, `BulkLoss`, `EarnedPremDIR`, `EarnedPremCeded`, `EarnedPremNet`, `PostedReserves2007`.

---

## 4. Administrative / Governance Workbooks (2 XLSX Files — Header-Only Inspection)

| File | Sheets | Dimensions | Observed Row-1 Headers |
|---|---:|---|---|
| `dataset/LDS_REQUEST_WORKSHEET_2026_11_12.xlsx` | 7 | `A1:D218`, `A1:WZM76`, `A1:WZK66`, `A1:AH28`, `A1:AH27`, `A1:O25`, `A1:A73` | `Form updated 11/12/2026`, `Selection Boxes` (CMS Limited Data Set request form) |
| `dataset/Research_DUAs_Report_Q3_2026.xlsx` | 1 | `Quarterly Report` (`A1:C2406`, 2,406 row elements) | `ORGANIZATION NAME`, `DUA CATEGORY`, `PROJECT/ STUDY NAME` |
