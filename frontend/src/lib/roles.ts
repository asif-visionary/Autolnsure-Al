export type AppRole =
  | "customer"
  | "claims_officer"
  | "fraud_investigator"
  | "finance_manager"
  | "admin";

const VALID_ROLES = new Set<AppRole>([
  "customer",
  "claims_officer",
  "fraud_investigator",
  "finance_manager",
  "admin",
]);

export function normalizeRole(role?: string | null): AppRole {
  if (role && VALID_ROLES.has(role as AppRole)) {
    return role as AppRole;
  }
  return "customer";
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
    case "customer":
    default:
      return "/customer/dashboard";
  }
}

export function getRoleDisplayName(role?: string | null): string {
  switch (normalizeRole(role)) {
    case "claims_officer":
      return "Claims Officer";
    case "fraud_investigator":
      return "Fraud Investigator";
    case "finance_manager":
      return "Finance Manager";
    case "admin":
      return "Administrator";
    case "customer":
    default:
      return "Customer";
  }
}
