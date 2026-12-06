# AutoInsure AI — Data Quality & Relationship Report

**Audit Date:** 2026-12-06  
**Scope:** All 20 files in `dataset/` (no raw files modified or deleted).

---

## 1. Duplicate & Version Comparison (`*_pos.csv` vs `*_pos*98-07*.csv`)

Every pair was compared using SHA-256 hashes, column schemas, row counts, accident/development year ranges, and exact DataFrame equality. **None of the 6 pairs are duplicates** — each pair represents **two non-overlapping accident-year cohorts** (`1988–1997` vs `1998–2007`) with different loss/reserve column naming conventions:

| Cohort A (1988–1997) | Rows A | Cohort B (1998–2007) | Rows B | Same Hash | Same Schema | Exact Equal |
|---|---:|---|---:|---|---|---|
| `ppauto_pos.csv` | 14,600 | `ppauto_pos98-07 (1).csv` | 13,250 | No | No (`_B` vs std) | No |
| `comauto_pos.csv` | 15,800 | `comauto_pos_98-07.csv` | 14,640 | No | No (`_C` vs std) | No |
| `wkcomp_pos.csv` | 13,200 | `wkcomp_pos_98-07.csv` | 12,100 | No | No (`_D` vs std) | No |
| `medmal_pos.csv` | 3,400 | `medmal_pos_98-07.csv` | 3,290 | No | No (`_F2` vs std) | No |
| `prodliab_pos.csv` | 7,000 | `prodliab_pos_98-07.csv` | 6,350 | No | No (`_R1` vs std) | No |
| `othliab_pos.csv` | 23,900 | `othliab_pos_98-07.csv` | 22,020 | No | No (`_h1` vs std) | No |

---

## 2. Missing Values, Sentinels & Duplicate Rows

| Dataset | Rows | Cols | Exact Dup Rows | Missing / Sentinel Observations |
|---|---:|---:|---:|---|
| `fraud_oracle.csv` | 15,420 | 33 | 0 | 0 `NaN`s; string `'0'` sentinel appears in `MonthClaimed` / `DayOfWeekClaimed`. |
| `insurance_claims.csv` | 1,000 | 40 | 0 | `_c39` is 100% null (1,000/1,000); `authorities_contacted` has 91 nulls; `'?'` sentinels in `collision_type` (178), `property_damage` (360), `police_report_available` (343). |
| `Train.csv` | 5,410 | 2 | 0 | 0 missing values. |
| `Train_Beneficiarydata.csv` | 138,556 | 25 | 0 | `DOD` missing in 137,135 rows (98.97% — expected for living beneficiaries). |
| `Train_Inpatientdata.csv` | 40,474 | 30 | 0 | Sparse secondary diagnosis/procedure codes (`ClmProcedureCode_6` 100% null); `DeductibleAmtPaid` missing in 899 rows; `AttendingPhysician` missing in 112 rows. |
| `Train_Outpatientdata.csv` | 517,737 | 27 | 0 | Sparse secondary diagnosis/procedure codes (`ClmProcedureCode_5`/`6` 100% null); `ClmDiagnosisCode_1` missing in 10,453 rows; `ClmAdmitDiagnosisCode` missing in 412,312 rows; `AttendingPhysician` missing in 1,396 rows. |
| All 12 `*_pos*.csv` | 3,290–23,900 | 13 | 0 | 0 missing values and 0 exact duplicate rows across all 12 CAS triangle files. |

---

## 3. Health Dataset Relationship Integrity & Leakage Analysis

- **Referential Integrity:**
  - `Train.csv` has **5,410** unique `Provider`s (`PotentialFraud`: `No` = 4,904 [90.65%], `Yes` = 506 [9.35%]).
  - **0** `Provider`s in Inpatient or Outpatient data are missing from `Train.csv`.
  - **0** `Provider`s in `Train.csv` lack claims.
  - **0** `BeneID`s in Inpatient or Outpatient data are missing from `Train_Beneficiarydata.csv`.
  - **0** overlapping `ClaimID`s between Inpatient (`40,474`) and Outpatient (`517,737`).
- **Modelling Unit & Leakage Risks:**
  - `PotentialFraud` is strictly a **Provider-level** label. Treating it as a claim-level label without **Provider-grouped splits** (`GroupKFold` / `StratifiedGroupKFold` by `Provider`) leaks provider identity across train/test folds.
  - `Beneficiary` annual totals (`IPAnnualReimbursementAmt`, `OPAnnualReimbursementAmt`) aggregate full-year spending across all claims and must not be leaked into single-claim cost predictions without strict temporal/leave-one-claim-out handling.

---

## 4. Class Imbalance Summary

- `fraud_oracle.csv` (`FraudFound_P`): `0` = 14,497 (94.01%), `1` = 923 (5.99%) — **imbalanced (~15.7:1)**.
- `insurance_claims.csv` (`fraud_reported`): `N` = 753 (75.3%), `Y` = 247 (24.7%) — **moderate imbalance (~3.05:1)**, small sample size (`n = 1,000`).
- `Train.csv` (`PotentialFraud`): `No` = 4,904 (90.65%), `Yes` = 506 (9.35%) — **imbalanced (~9.7:1)** at provider level.
