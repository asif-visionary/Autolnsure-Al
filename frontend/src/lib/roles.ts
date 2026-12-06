export type AppRole =
  | "customer"
  | "claims_officer"
  | "underwriter"
  | "document_verifier"
  | "fraud_investigator"
  | "customer_support"
  | "finance_manager"
  | "operations_supervisor"
  | "admin"
  | "super_admin";

const VALID_ROLES = new Set<AppRole>([
  "customer",
  "claims_officer",
  "underwriter",
  "document_verifier",
  "fraud_investigator",
  "customer_support",
  "finance_manager",
  "operations_supervisor",
  "admin",
  "super_admin",
]);

export function normalizeRole(role?: string | null): AppRole {
  if (role && VALID_ROLES.has(role as AppRole)) {
    return role as AppRole;
  }
  return "customer";
}

export function isStaffRole(role?: string | null): boolean {
  return normalizeRole(role) !== "customer";
}

export function getRoleDashboardPath(role?: string | null): string {
  switch (normalizeRole(role)) {
    case "claims_officer":
      return "/claims/dashboard";
    case "fraud_investigator":
      return "/fraud/dashboard";
    case "finance_manager":
      return "/finance/dashboard";
    case "admin":
      return "/admin/dashboard";
    case "super_admin":
      return "/super-admin/dashboard";
    case "underwriter":
    case "document_verifier":
    case "customer_support":
    case "operations_supervisor":
      return "/staff/overview";
    case "customer":
    default:
      return "/customer/dashboard";
  }
}

export function getRoleDisplayName(role?: string | null): string {
  switch (normalizeRole(role)) {
    case "claims_officer":
      return "Claims Officer";
    case "underwriter":
      return "Underwriter";
    case "document_verifier":
      return "Document Verification Officer";
    case "fraud_investigator":
      return "Fraud and Risk Analyst";
    case "customer_support":
      return "Customer Support Executive";
    case "finance_manager":
      return "Finance Officer";
    case "operations_supervisor":
      return "Operations Supervisor";
    case "admin":
      return "Administrator";
    case "super_admin":
      return "Super Administrator";
    case "customer":
    default:
      return "Customer";
  }
}
