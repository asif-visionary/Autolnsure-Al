import type { LucideIcon } from "lucide-react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BookOpen,
  Bot,
  Briefcase,
  Car,
  CheckCircle2,
  ClipboardCheck,
  ClipboardList,
  Cpu,
  CreditCard,
  Database,
  FileCheck2,
  FileSearch,
  FolderOpen,
  HeartPulse,
  History,
  Landmark,
  LayoutDashboard,
  LifeBuoy,
  Lock,
  MapPin,
  Receipt,
  Scale,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Umbrella,
  ShieldPlus,
  Truck,
  User,
  Users,
} from "lucide-react";
import type { AppRole } from "./roles";

export interface NavSubItem {
  to: string;
  label: string;
}

export interface NavMenuItem {
  to: string;
  label: string;
  icon: LucideIcon;
  children?: NavSubItem[];
}

export const ROLE_NAV_MENUS: Record<AppRole, NavMenuItem[]> = {
  customer: [
    { to: "/customer/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { to: "/health/dashboard", label: "Health Insurance", icon: HeartPulse },
    { to: "/life/dashboard", label: "Life Insurance", icon: Umbrella },
    { to: "/vehicles", label: "My Vehicles", icon: Car },
    { to: "/policies", label: "My Policies", icon: ShieldPlus },
    {
      to: "/claims",
      label: "Claims",
      icon: ClipboardList,
      children: [
        { to: "/claims/new", label: "Submit a Claim" },
        { to: "/claims", label: "My Claims" },
        { to: "/claims?view=status", label: "Claim Status" },
      ],
    },
    { to: "/documents", label: "Documents", icon: FolderOpen },
    {
      to: "/payments",
      label: "Payments",
      icon: CreditCard,
      children: [
        { to: "/payments", label: "Payment History" },
        { to: "/payments?view=refunds", label: "Refund Status" },
      ],
    },
    { to: "/garages", label: "Garage Locator", icon: MapPin },
    { to: "/roadside", label: "Roadside Assistance", icon: Truck },
    { to: "/education", label: "InsureMate & Knowledge", icon: Bot },
    { to: "/profile", label: "Profile and Settings", icon: User },
    { to: "/support", label: "Help and Support", icon: LifeBuoy },
  ],
  claims_officer: [
    { to: "/claims/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { to: "/staff/claims/assigned", label: "Assigned Claims", icon: Briefcase },
    {
      to: "/staff/claims",
      label: "Claim Management",
      icon: ClipboardList,
      children: [
        { to: "/staff/claims/new", label: "New Claims" },
        { to: "/staff/claims/in-review", label: "In Review" },
        { to: "/staff/claims/pending-information", label: "Pending Information" },
        { to: "/staff/claims/completed", label: "Completed Claims" },
      ],
    },
    { to: "/staff/documents/verification", label: "Document Verification", icon: FileCheck2 },
    {
      to: "/staff/claims/ai-assessment",
      label: "AI Claim Assessment",
      icon: Cpu,
      children: [
        { to: "/staff/claims/amount-prediction", label: "Claim Amount Prediction" },
        { to: "/staff/claims/damage-assessment", label: "Damage Assessment" },
        { to: "/staff/claims/estimation-explanation", label: "Estimation Explanation" },
      ],
    },
    { to: "/staff/claims/decision-queue", label: "Claim Decision Queue", icon: ClipboardCheck },
    { to: "/staff/claims/history", label: "Claim History", icon: History },
    { to: "/staff/reports", label: "Reports and Analytics", icon: BarChart3 },
    { to: "/staff/notifications", label: "Notifications", icon: Activity },
    { to: "/staff/profile", label: "Profile and Settings", icon: User },
  ],
  fraud_investigator: [
    { to: "/fraud/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { to: "/fraud/dashboard?section=alerts", label: "Fraud Alerts", icon: AlertTriangle },
    { to: "/fraud/dashboard?section=queue", label: "Investigation Queue", icon: ClipboardList },
    { to: "/fraud/dashboard?section=cases", label: "Case Management", icon: Briefcase },
    { to: "/fraud/dashboard?section=risk", label: "Risk Assessment", icon: ShieldAlert },
    { to: "/fraud/dashboard?section=evidence", label: "Evidence Management", icon: FileSearch },
    { to: "/fraud/dashboard?section=history", label: "Investigation History", icon: History },
    { to: "/fraud/dashboard?section=analytics", label: "Fraud Analytics", icon: BarChart3 },
    { to: "/fraud/dashboard?section=reports", label: "Reports", icon: BookOpen },
    { to: "/fraud/dashboard?section=audit", label: "Audit Trail", icon: Scale },
    { to: "/profile", label: "Profile and Settings", icon: User },
  ],
  finance_manager: [
    { to: "/finance/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { to: "/finance/dashboard?section=overview", label: "Financial Overview", icon: Landmark },
    { to: "/finance/dashboard?section=reserves", label: "Claim Reserves", icon: Database },
    { to: "/finance/dashboard?section=reserve-prediction", label: "Reserve Prediction", icon: Cpu },
    { to: "/finance/dashboard?section=payments", label: "Payment Monitoring", icon: CreditCard },
    { to: "/finance/dashboard?section=refunds", label: "Refund Monitoring", icon: Receipt },
    { to: "/finance/dashboard?section=settlements", label: "Settlement Records", icon: CheckCircle2 },
    { to: "/finance/dashboard?section=analytics", label: "Financial Analytics", icon: BarChart3 },
    { to: "/finance/dashboard?section=reports", label: "Reports", icon: BookOpen },
    { to: "/finance/dashboard?section=reconciliation", label: "Audit and Reconciliation", icon: Scale },
    { to: "/profile", label: "Profile and Settings", icon: User },
  ],
  admin: [
    { to: "/admin/dashboard", label: "Admin Dashboard", icon: LayoutDashboard },
    {
      to: "/admin/dashboard?section=users",
      label: "User Management",
      icon: Users,
      children: [
        { to: "/admin/dashboard?section=users-customers", label: "Customers" },
        { to: "/admin/dashboard?section=users-claims", label: "Claims Officers" },
        { to: "/admin/dashboard?section=users-fraud", label: "Fraud Investigators" },
        { to: "/admin/dashboard?section=users-finance", label: "Finance Managers" },
        { to: "/admin/dashboard?section=users-admins", label: "Administrators" },
      ],
    },
    { to: "/admin/dashboard?section=roles", label: "Role and Permission Management", icon: Lock },
    { to: "/admin/dashboard?section=claims-oversight", label: "Claims Oversight", icon: ClipboardList },
    { to: "/admin/dashboard?section=products", label: "Insurance Product Management", icon: ShieldPlus },
    { to: "/admin/dashboard?section=ai-models", label: "AI Model Management", icon: Cpu },
    { to: "/admin/dashboard?section=health", label: "Integration Health", icon: Activity },
    { to: "/admin/dashboard?section=config", label: "System Configuration", icon: Settings },
    { to: "/admin/dashboard?section=security", label: "Security and Access Control", icon: ShieldCheck },
    { to: "/admin/dashboard?section=audit-logs", label: "Audit Logs", icon: Scale },
    { to: "/admin/dashboard?section=analytics", label: "Platform Analytics", icon: BarChart3 },
    { to: "/profile", label: "Profile and Settings", icon: User },
  ],
  underwriter: [
    { to: "/staff/overview", label: "Overview", icon: LayoutDashboard },
    { to: "/staff/tasks", label: "My Tasks", icon: ClipboardCheck },
    { to: "/staff/applications", label: "Applications", icon: FileSearch },
    { to: "/staff/documents", label: "Document Verification", icon: FileCheck2 },
    { to: "/staff/copilot", label: "AI Copilot", icon: Bot },
    { to: "/staff/reports", label: "Reports and Analytics", icon: BarChart3 },
    { to: "/staff/notifications", label: "Notifications", icon: Activity },
    { to: "/staff/profile", label: "My Profile", icon: User },
  ],
  document_verifier: [
    { to: "/staff/overview", label: "Overview", icon: LayoutDashboard },
    { to: "/staff/tasks", label: "My Tasks", icon: ClipboardCheck },
    { to: "/staff/documents", label: "Document Verification", icon: FileCheck2 },
    { to: "/staff/claims", label: "Claims Management", icon: ClipboardList },
    { to: "/staff/applications", label: "Applications", icon: FileSearch },
    { to: "/staff/copilot", label: "AI Copilot", icon: Bot },
    { to: "/staff/notifications", label: "Notifications", icon: Activity },
    { to: "/staff/profile", label: "My Profile", icon: User },
  ],
  customer_support: [
    { to: "/staff/overview", label: "Overview", icon: LayoutDashboard },
    { to: "/staff/tasks", label: "My Tasks", icon: ClipboardCheck },
    { to: "/staff/customers", label: "Customers", icon: Users },
    { to: "/staff/support", label: "Communications", icon: LifeBuoy },
    { to: "/staff/copilot", label: "AI Copilot", icon: Bot },
    { to: "/staff/notifications", label: "Notifications", icon: Activity },
    { to: "/staff/profile", label: "My Profile", icon: User },
  ],
  operations_supervisor: [
    { to: "/staff/overview", label: "Overview", icon: LayoutDashboard },
    { to: "/staff/tasks", label: "My Tasks", icon: ClipboardCheck },
    { to: "/staff/applications", label: "Applications", icon: FileSearch },
    { to: "/staff/claims", label: "Claims Management", icon: ClipboardList },
    { to: "/staff/documents", label: "Document Verification", icon: FileCheck2 },
    { to: "/staff/fraud", label: "Fraud and Risk", icon: ShieldAlert },
    { to: "/staff/copilot", label: "AI Copilot", icon: Bot },
    { to: "/staff/support", label: "Communications", icon: LifeBuoy },
    { to: "/staff/reports", label: "Reports and Analytics", icon: BarChart3 },
    { to: "/staff/notifications", label: "Notifications", icon: Activity },
    { to: "/staff/profile", label: "My Profile", icon: User },
  ],
  super_admin: [
    { to: "/staff/overview", label: "Overview", icon: LayoutDashboard },
    { to: "/staff/tasks", label: "My Tasks", icon: ClipboardCheck },
    { to: "/staff/applications", label: "Applications", icon: FileSearch },
    { to: "/staff/claims", label: "Claims Management", icon: ClipboardList },
    { to: "/staff/documents", label: "Document Verification", icon: FileCheck2 },
    { to: "/staff/fraud", label: "Fraud and Risk", icon: ShieldAlert },
    { to: "/staff/copilot", label: "AI Copilot", icon: Bot },
    { to: "/staff/customers", label: "Customers", icon: Users },
    { to: "/staff/support", label: "Communications", icon: LifeBuoy },
    { to: "/staff/finance", label: "Finance Operations", icon: Landmark },
    { to: "/staff/reports", label: "Reports and Analytics", icon: BarChart3 },
    { to: "/staff/admin", label: "Staff Provisioning", icon: ShieldCheck },
    { to: "/staff/notifications", label: "Notifications", icon: Activity },
    { to: "/staff/profile", label: "My Profile", icon: User },
  ],
};

export interface StaffSidebarChildItem {
  key: string;
  to: string;
  label: string;
  requiredPermission?: string;
}

export interface StaffSidebarNavItem {
  key: string;
  to: string;
  label: string;
  icon: LucideIcon;
  requiredPermission?: string;
  children?: StaffSidebarChildItem[];
}

export const STAFF_SIDEBAR_ITEMS: StaffSidebarNavItem[] = [
  { key: "overview", to: "/staff/overview", label: "Overview", icon: LayoutDashboard, requiredPermission: "staff.dashboard.view" },
  { key: "tasks", to: "/staff/tasks", label: "My Tasks", icon: ClipboardCheck, requiredPermission: "tasks.read.own" },
  { key: "applications", to: "/staff/applications", label: "Applications", icon: FileSearch, requiredPermission: "applications.read" },
  {
    key: "claims",
    to: "/staff/claims",
    label: "Claim Management",
    icon: ClipboardList,
    requiredPermission: "claims.read",
    children: [
      { key: "claims-assigned", to: "/staff/claims/assigned", label: "Assigned Claims", requiredPermission: "claims.read" },
      { key: "claims-new", to: "/staff/claims/new", label: "New Claims", requiredPermission: "claims.read" },
      { key: "claims-in-review", to: "/staff/claims/in-review", label: "In Review", requiredPermission: "claims.read" },
      { key: "claims-pending-info", to: "/staff/claims/pending-information", label: "Pending Information", requiredPermission: "claims.read" },
      { key: "claims-completed", to: "/staff/claims/completed", label: "Completed Claims", requiredPermission: "claims.read" },
    ],
  },
  { key: "documents", to: "/staff/documents/verification", label: "Document Verification", icon: FileCheck2, requiredPermission: "documents.read" },
  {
    key: "ai-assessment",
    to: "/staff/claims/ai-assessment",
    label: "AI Claim Assessment",
    icon: Cpu,
    requiredPermission: "claims.read",
    children: [
      { key: "amount-prediction", to: "/staff/claims/amount-prediction", label: "Claim Amount Prediction", requiredPermission: "claims.read" },
      { key: "damage-assessment", to: "/staff/claims/damage-assessment", label: "Damage Assessment", requiredPermission: "claims.read" },
      { key: "estimation-explanation", to: "/staff/claims/estimation-explanation", label: "Estimation Explanation", requiredPermission: "claims.read" },
    ],
  },
  { key: "decision-queue", to: "/staff/claims/decision-queue", label: "Claim Decision Queue", icon: ClipboardCheck, requiredPermission: "claims.decide" },
  { key: "claim-history", to: "/staff/claims/history", label: "Claim History", icon: History, requiredPermission: "claims.read" },
  { key: "fraud", to: "/staff/fraud", label: "Fraud and Risk", icon: ShieldAlert, requiredPermission: "fraud.read" },
  { key: "copilot", to: "/staff/copilot", label: "AI Copilot", icon: Bot, requiredPermission: "copilot.use" },
  { key: "customers", to: "/staff/customers", label: "Customers", icon: Users, requiredPermission: "customers.search" },
  { key: "support", to: "/staff/support", label: "Communications", icon: LifeBuoy, requiredPermission: "support.read" },
  { key: "finance", to: "/staff/finance", label: "Finance", icon: Landmark, requiredPermission: "finance.read" },
  { key: "reports", to: "/staff/reports", label: "Reports and Analytics", icon: BarChart3, requiredPermission: "reports.read" },
  { key: "admin", to: "/staff/admin", label: "Staff Provisioning", icon: ShieldCheck, requiredPermission: "admin.staff.manage" },
  { key: "notifications", to: "/staff/notifications", label: "Notifications", icon: Activity },
  { key: "profile", to: "/staff/profile", label: "My Profile", icon: User },
];
