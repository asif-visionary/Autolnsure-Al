# AutoInsure AI — Dataset Licenses & Governance Assessment

**Audit Date:** 2026-12-06  
**Important:** No `LICENSE` or `NOTICE` files exist inside `dataset/`. Upstream licenses are **not assumed or fabricated**; each dataset requires explicit license/permission verification prior to commercial production deployment.

| Dataset Group | Files | Provenance Observed | License / Governance Status | Commercial Production Readiness |
|---|---|---|---|---|
| **Motor Fraud Benchmarks** | `fraud_oracle.csv`, `insurance_claims.csv` | Publicly circulated auto-claim ML benchmark CSVs (no embedded license file). | **Unverified upstream license** in workspace. | Verify source license/redistribution rights before commercial use; suitable for offline R&D/baseline prototyping only until cleared. |
| **CAS Loss Reserve Triangles** | `ppauto_pos*.csv`, `comauto_pos*.csv`, `wkcomp_pos*.csv`, `medmal_pos*.csv`, `prodliab_pos*.csv`, `othliab_pos*.csv` (12 files) | Casualty Actuarial Society (CAS) NAIC Schedule P Loss Reserve Database (publicly published actuarial research data). | **CAS Research / Educational terms** (verify current CAS terms of use; no license text bundled in `dataset/`). | Macro actuarial reserving benchmarks only; `wkcomp`, `medmal`, `prodliab`, `othliab` are non-motor/non-health/non-life lines. |
| **Health Provider Fraud** | `Train.csv`, `Train_Beneficiarydata.csv`, `Train_Inpatientdata.csv`, `Train_Outpatientdata.csv` | Medicare Healthcare Provider Fraud Detection benchmark (de-identified/synthetic CMS-style claims). | **Unverified upstream competition/benchmark terms** in workspace. | Verify benchmark/redistribution license; do not treat as Indian ABDM/IRDAI health claim distributions without domain adaptation. |
| **CMS Administrative Workbooks** | `LDS_REQUEST_WORKSHEET_2026_11_12.xlsx`, `Research_DUAs_Report_Q3_2026.xlsx` | CMS Limited Data Set (LDS) request form & CMS Research Data Use Agreements (DUAs) quarterly report. | **Administrative / Governance documents — NOT ML datasets.** | **Do NOT use for ML training, feature extraction, or public redistribution.** Treat as potentially sensitive governance records. |

## Governance Recommendations
1. **Exclude XLSX governance files** from all ML pipelines, feature stores, and public repositories.
2. **Record explicit upstream license approvals** before promoting any benchmark-trained weights to regulated production scoring.
3. **Never merge unrelated lines** (e.g., do not combine Workers' Comp, Medical Malpractice, or Product Liability triangles with Motor or Health claim tables).
