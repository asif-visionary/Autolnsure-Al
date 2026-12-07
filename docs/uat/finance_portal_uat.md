# Finance Portal UAT — AutoInsure AI

- **Scope:** `UAT-FIN-01` through `UAT-FIN-03` covering settlement eligibility, beneficiary verification, maker-checker financial approval, idempotent sandbox payout execution, webhook verification, and bank/provider reconciliation.
- **Key Acceptance Rules:**
  - Only claims with an authorised claim decision enter the settlement queue; predicted ML amounts cannot become payable amounts.
  - Maker-checker prevents self-approval; duplicate payouts are blocked; reconciliation discrepancies must be resolved before marking `RECONCILED`.
  - No real funds are moved during UAT.
- **Human UAT Execution Status:** `READY_FOR_TEST` (awaiting Staging deployment & Finance Representative tester).
