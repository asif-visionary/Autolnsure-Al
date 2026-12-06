# AutoInsure AI — ML Task Suitability & Dataset Mapping

**Audit Date:** 2026-12-06  
**Constraint:** No models were trained during this audit. Aggregate reserving triangles cannot train individual claim reserve models.

---

## 1. Motor Claim Amount Regression
- **Candidate Dataset:** `dataset/insurance_claims.csv` (`n = 1,000` rows).
- **Target Variable:** `total_claim_amount` (continuous INR/USD currency units; `0` missing).
- **Candidate Features:** `months_as_customer`, `age`, `policy_csl`, `policy_deductable`, `policy_annual_premium`, `incident_type`, `collision_type`, `incident_severity`, `number_of_vehicles_involved`, `bodily_injuries`, `witnesses`, `auto_make`, `auto_model`, `auto_year`.
- **Leakage Risks:** **CRITICAL** — `injury_claim`, `property_claim`, and `vehicle_claim` sum directly to `total_claim_amount` and **must be excluded** from predictors.
- **Limitations:** Small sample (`1,000` rows), US state/policy schema (`policy_csl`, `insured_zip`), `'?'` sentinels in 3 columns, `_c39` all-null.
- **Suitability:** **Baseline prototype only** (insufficient scale/Indian market fidelity for production motor severity pricing without local claim data).

## 2. Motor Fraud Classification
- **Candidate Datasets:** `dataset/fraud_oracle.csv` (`n = 15,420`) and `dataset/insurance_claims.csv` (`n = 1,000`).
- **Target Variables:** `FraudFound_P` (`5.99%` positive) in `fraud_oracle.csv`; `fraud_reported` (`24.7%` positive) in `insurance_claims.csv`.
- **Candidate Features:** Claim timing/lag (`Days_Policy_Accident`, `Days_Policy_Claim`, `PastNumberOfClaims`), incident circumstances (`Fault`, `PoliceReportFiled`, `WitnessPresent`, `incident_severity`), vehicle/policy attributes.
- **Class Imbalance & Quality:** `fraud_oracle.csv` has 15.7:1 imbalance and `'0'` string sentinels in `MonthClaimed`/`DayOfWeekClaimed`; `insurance_claims.csv` has `'?'` sentinels and small `n`.
- **Leakage Risks:** Do not merge the two datasets (incompatible schemas and 1994–1996 vs 2015 eras). Exclude `PolicyNumber` / `policy_number` identifiers.
- **Suitability:** **Suitable for baseline tabular fraud classification** (`fraud_oracle.csv` preferred for sample size; `insurance_claims.csv` useful as secondary benchmark).

## 3. Health Provider Fraud Classification
- **Candidate Datasets:** `Train.csv` (`5,410` providers) joined with `Train_Inpatientdata.csv` (`40,474` claims), `Train_Outpatientdata.csv` (`517,737` claims), and `Train_Beneficiarydata.csv` (`138,556` beneficiaries).
- **Appropriate Modelling Unit:** **Provider** (`5,410` rows) using aggregated inpatient/outpatient/beneficiary features (claim counts, mean/sum `InscClaimAmtReimbursed`, unique beneficiaries, physician concentration, diagnosis/procedure diversity, inpatient admission length of stay).
- **Target Variable:** `PotentialFraud` (`Yes` = 506 [9.35%], `No` = 4,904 [90.65%]).
- **Leakage Risks:** Never treat `PotentialFraud` as an independent claim-level label without `Provider`-grouped splits; avoid leaking provider IDs.
- **Suitability:** **Suitable for baseline provider-level fraud classification.**

## 4. Health Claim Cost Modelling
- **Candidate Datasets:** `Train_Inpatientdata.csv` (`40,474` rows) and `Train_Outpatientdata.csv` (`517,737` rows) joined with `Train_Beneficiarydata.csv`.
- **Target Variable:** `InscClaimAmtReimbursed` (per-claim reimbursed amount).
- **Leakage Risks:** `IPAnnualReimbursementAmt` / `OPAnnualReimbursementAmt` in `Train_Beneficiarydata.csv` include full-year claim totals and **must be excluded** when predicting individual claim cost.
- **Limitations:** US Medicare coding (ICD-9 / DRG `DiagnosisGroupCode`), 2008–2009 dates, sparse secondary diagnosis/procedure codes.
- **Suitability:** **Suitable for baseline claim-cost regression** (separate models or setting indicator for inpatient vs outpatient).

## 5. Aggregate Loss Reserving
- **Candidate Datasets:** Motor triangles (`ppauto_pos.csv` + `ppauto_pos98-07 (1).csv`; `comauto_pos.csv` + `comauto_pos_98-07.csv`) and non-motor triangles (`wkcomp`, `medmal`, `prodliab`, `othliab`).
- **Target Variables:** `IncurredLosses`/`IncurLoss_*`, `CumPaidLoss*`, `PostedReserves*` at `(GRCODE, AccidentYear, DevelopmentLag)` macro level.
- **Critical Limitation:** These are **aggregate insurer-level loss triangles**, **NOT** individual claim records. They **cannot** be used to train individual claim-level reserve estimation models.
- **Suitability:** **Suitable only for macro actuarial reserving** (Chain-Ladder / Bornhuetter-Ferguson / aggregate IBNR benchmarking on harmonized `1988–2007` Motor cohorts).

## 6. Life Insurance Modelling
- **Candidate Datasets:** **NONE** in `dataset/`.
- **Missing Requirements:** No life underwriting, mortality, lapse, or life death-claim datasets exist in `dataset/`.
- **Suitability:** **Not suitable / Not possible** with current `dataset/` contents.

## 7. OCR / Document Processing & Administrative Files
- **OCR / Document Processing:** **NONE** (0 PDFs, 0 images, 0 annotated document JSONs in `dataset/`).
- **Administrative / Governance:** `LDS_REQUEST_WORKSHEET_2026_11_12.xlsx` and `Research_DUAs_Report_Q3_2026.xlsx` — **excluded from all ML tasks**.
