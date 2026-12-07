# RBAC Permission Matrix — AutoInsure AI

Authoritative roles are stored in `user_roles.role` and granular staff permissions in `role_permissions` (`backend/app/modules/staff/rbac.py`).

| Role | Scope & Core Capabilities | Prohibited Actions |
| :--- | :--- | :--- |
| `customer` | Own profile, vehicles, policies, claims, documents, payments, notifications, InsureMate | Cross-customer access, staff/admin endpoints, fraud flags, reserves |
| `claims_officer` | Assigned claims, claim decisions (`claims.decide`), escalations, customer-visible/internal notes | Finance settlement approval, role management, platform config |
| `underwriter` | Applications (`applications.read`, `applications.underwrite`), documents | Claim settlement payouts, admin staff management |
| `document_verifier` | Document review & verification (`documents.read`, `documents.verify`) | Final claim approval, financial payouts |
| `fraud_investigator` | Fraud alerts & investigations (`fraud.read`, `fraud.investigate`) | Direct settlement payouts, bypassing claim decision workflow |
| `customer_support` | Scoped customer search, support tickets (`support.read`, `support.write`) | Claim approval, refunds/settlements, fraud notes |
| `finance_manager` | Settlements, maker-checker approvals (`finance.settlement.approve`), refunds, reconciliation | Altering claim assessments or fraud investigations |
| `operations_supervisor` | Team task assignment, department oversight, exceptions | Global super-admin security/config mutations |
| `admin` | Staff/customer management, departments, products, AI config, SLA/exceptions | Unrestricted financial settlement approval, super-admin governance |
| `super_admin` | Global config, admin management, security incidents, maintenance, system health | Bypassing audit logging or financial maker-checker controls |
