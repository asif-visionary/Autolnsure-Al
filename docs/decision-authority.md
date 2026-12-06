# AutoInsure AI — Delegated Decision Authority Rules

- **Permission Gate:** Requires active `StaffProfile` (`employment_status = 'active'`, `account_status = 'active'`) and `claims.decide` permission.
- **Financial Limit Enforcement:** For `APPROVE`, `approved_amount_paise` must be `> 0` and `<= StaffProfile.claims_authority_limit_paise`; otherwise `403 AUTHORITY_LIMIT_EXCEEDED` is returned and the reviewer must `ESCALATE` or `REFER_TO_INSURER`.
- **Maker-Checker Separation:** Amounts `> 5_000_000` paise (`₹50,000`) require second approval by a different user (`approver_user_id != reviewer_user_id`); self-approval is blocked with `403 SEPARATION_OF_DUTIES_VIOLATION`.
- **Rejection Basis:** `REJECT` requires `rejection_reason_category` and `policy_clause_reference`.
