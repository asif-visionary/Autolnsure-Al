import React, { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { NotificationBellPopover } from "@/components/notifications/NotificationBellPopover";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Bot,
  Building2,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  ClipboardList,
  CreditCard,
  FileCheck2,
  FolderOpen,
  HelpCircle,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  Moon,
  Scale,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  ShieldPlus,
  Sliders,
  Sun,
  Users,
  WifiOff,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/contexts/AuthContext";
import { cn } from "@/lib/utils";
import type { StaffProfileData } from "@/types/staff";

interface NavItem {
  key: string;
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  permission?: string;
}

const ADMIN_NAV_ITEMS: NavItem[] = [
  { key: "overview", to: "/admin/overview", label: "Overview", icon: LayoutDashboard },
  { key: "customers", to: "/admin/customers", label: "Customers", icon: Users, permission: "admin.customers.manage" },
  { key: "staff", to: "/admin/staff", label: "Staff Management", icon: ShieldCheck, permission: "admin.staff.manage" },
  { key: "workload", to: "/admin/workload", label: "Workload Management", icon: Activity, permission: "tasks.assign.team" },
  { key: "roles", to: "/admin/roles", label: "Roles and Permissions", icon: Lock, permission: "admin.roles.manage" },
  { key: "departments", to: "/admin/departments", label: "Departments", icon: Building2, permission: "admin.departments.manage" },
  { key: "products", to: "/admin/products", label: "Insurance Products", icon: ShieldPlus, permission: "admin.products.manage" },
  { key: "policies", to: "/admin/policies", label: "Policies", icon: FolderOpen, permission: "applications.read" },
  { key: "applications", to: "/admin/applications", label: "Applications", icon: ClipboardCheck, permission: "applications.read" },
  { key: "claims", to: "/admin/claims", label: "Claims Overview", icon: ClipboardList, permission: "claims.read" },
  { key: "assignments", to: "/admin/assignments", label: "Assignments", icon: ClipboardCheck, permission: "tasks.assign.team" },
  { key: "exceptions", to: "/admin/exceptions", label: "Exceptions", icon: AlertTriangle, permission: "exceptions.read" },
  { key: "ai", to: "/admin/ai", label: "AI Agents", icon: Bot, permission: "admin.ai.manage" },
  { key: "documents", to: "/admin/documents", label: "Document Management", icon: FileCheck2, permission: "documents.read" },
  { key: "finance", to: "/admin/finance", label: "Payments & Transactions", icon: CreditCard, permission: "finance.read" },
  { key: "analytics", to: "/admin/analytics", label: "Reports and Analytics", icon: BarChart3, permission: "reports.read" },
  { key: "performance", to: "/admin/performance", label: "SLA & Performance", icon: Activity, permission: "performance.read" },
  { key: "notifications", to: "/admin/notifications", label: "Notifications", icon: Bell },
  { key: "audit", to: "/admin/audit", label: "Audit Logs", icon: Scale, permission: "admin.audit.read" },
  { key: "settings", to: "/admin/settings", label: "Settings", icon: Settings, permission: "admin.settings.manage" },
];

const SUPER_ADMIN_NAV_ITEMS: NavItem[] = [
  { key: "dashboard", to: "/super-admin/dashboard", label: "Global Dashboard", icon: LayoutDashboard },
  { key: "admins", to: "/super-admin/admins", label: "Admin Accounts", icon: ShieldAlert },
  { key: "permissions", to: "/super-admin/permissions", label: "Platform Permissions", icon: Lock },
  { key: "approvals", to: "/super-admin/approvals", label: "Approval Requests", icon: ClipboardCheck },
  { key: "configuration", to: "/super-admin/configuration", label: "Feature Flags & Config", icon: Sliders },
  { key: "security", to: "/super-admin/security", label: "Security & Revocation", icon: ShieldCheck },
  { key: "system-health", to: "/super-admin/system-health", label: "System Health", icon: Activity },
  { key: "audit", to: "/super-admin/audit", label: "Audit Records", icon: Scale },
];

export function AdminLayout({
  mode = "admin",
  title,
  profile,
  globalSearch = "",
  onGlobalSearchChange,
  children,
}: {
  mode?: "admin" | "super_admin";
  title: string;
  profile: StaffProfileData | null;
  globalSearch?: string;
  onGlobalSearchChange?: (val: string) => void;
  children: React.ReactNode;
}) {
  const isSuperAdmin = mode === "super_admin";
  const { authContext, isOffline, signOut } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  const perms = new Set(profile?.permissions ?? []);
  const navItems = isSuperAdmin
    ? SUPER_ADMIN_NAV_ITEMS
    : ADMIN_NAV_ITEMS.filter((item) => !item.permission || perms.has(item.permission));

  const handleLogout = async () => {
    await signOut();
    navigate(isSuperAdmin ? "/super-admin/login" : "/admin/login", { replace: true });
  };

  return (
    <div className="min-h-screen overflow-x-hidden bg-background text-foreground">
      <a
        href="#admin-main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground"
      >
        Skip to content
      </a>

      {isOffline && (
        <div role="status" className="flex items-center justify-center gap-2 bg-amber-600 px-4 py-2 text-xs font-medium text-white">
          <WifiOff className="h-4 w-4" aria-hidden="true" />
          Offline mode detected. Administrative changes are disabled until connectivity returns.
        </div>
      )}

      <div className="flex min-h-screen">
        <aside
          className={cn(
            "hidden shrink-0 border-r bg-card transition-[width] duration-150 lg:flex lg:flex-col",
            collapsed ? "w-[72px]" : "w-64"
          )}
        >
          <div className="flex h-14 items-center justify-between border-b px-3">
            <div className="flex items-center gap-2 overflow-hidden">
              {isSuperAdmin ? (
                <ShieldAlert className="h-5 w-5 shrink-0 text-destructive" aria-hidden="true" />
              ) : (
                <ShieldCheck className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
              )}
              {!collapsed && (
                <span className="truncate text-sm font-bold tracking-tight">
                  {isSuperAdmin ? "Super Admin" : "AutoInsure Admin"}
                </span>
              )}
            </div>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setCollapsed((p) => !p)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="h-8 w-8"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </Button>
          </div>

          <nav aria-label={isSuperAdmin ? "Super Admin Navigation" : "Admin Navigation"} className="flex-1 space-y-1 overflow-y-auto p-2.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = location.pathname === item.to;
              return (
                <Link
                  key={item.key}
                  to={item.to}
                  title={collapsed ? item.label : undefined}
                  className={cn(
                    "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    active
                      ? isSuperAdmin
                        ? "bg-destructive text-destructive-foreground"
                        : "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground",
                    collapsed && "justify-center px-2"
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {!collapsed && <span className="truncate">{item.label}</span>}
                </Link>
              );
            })}
          </nav>

          {!collapsed && profile?.role === "super_admin" && (
            <div className="border-t p-3 text-xs">
              <Link
                to={isSuperAdmin ? "/admin/overview" : "/super-admin/dashboard"}
                className="font-medium text-primary hover:underline"
              >
                {isSuperAdmin ? "Switch to Admin Portal →" : "Switch to Super Admin →"}
              </Link>
            </div>
          )}

          <div className="border-t p-2.5">
            <Button
              variant="ghost"
              size="sm"
              className={cn("w-full justify-start text-muted-foreground", collapsed && "justify-center px-2")}
              onClick={() => void handleLogout()}
            >
              <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
              {!collapsed && <span className="ml-2">Logout</span>}
            </Button>
          </div>
        </aside>

        {mobileOpen && (
          <div className="fixed inset-0 z-40 flex lg:hidden">
            <div className="fixed inset-0 bg-black/50" onClick={() => setMobileOpen(false)} aria-hidden="true" />
            <aside className="relative z-50 flex w-64 flex-col bg-card shadow-xl">
              <div className="flex h-14 items-center justify-between border-b px-4">
                <span className="text-sm font-bold">{isSuperAdmin ? "Super Admin" : "AutoInsure Admin"}</span>
                <Button variant="ghost" size="icon" onClick={() => setMobileOpen(false)} aria-label="Close menu">
                  <X className="h-4 w-4" />
                </Button>
              </div>
              <nav className="flex-1 space-y-1 overflow-y-auto p-3">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.key}
                      to={item.to}
                      onClick={() => setMobileOpen(false)}
                      className="flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </nav>
            </aside>
          </div>
        )}

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b bg-card/95 px-4 backdrop-blur">
            <div className="flex min-w-0 items-center gap-3">
              <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open menu">
                <Menu className="h-5 w-5" />
              </Button>
              <h1 className="truncate text-base font-semibold sm:text-lg">{title}</h1>
              <Badge variant={isSuperAdmin ? "destructive" : "secondary"} className="hidden sm:inline-flex">
                {isSuperAdmin ? "SUPER ADMIN GOVERNANCE" : "ADMIN PORTAL"}
              </Badge>
            </div>

            <div className="flex items-center gap-2">
              {onGlobalSearchChange && (
                <div className="relative hidden md:block">
                  <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                  <Input
                    type="search"
                    value={globalSearch}
                    onChange={(e) => onGlobalSearchChange(e.target.value)}
                    placeholder="Search platform..."
                    aria-label="Global admin search"
                    className="h-8 w-48 pl-8 text-xs lg:w-60"
                  />
                </div>
              )}

              <NotificationBellPopover />

              <Button variant="ghost" size="icon" className="h-8 w-8" onClick={() => setHelpOpen((p) => !p)} aria-label="Help">
                <HelpCircle className="h-4 w-4" />
              </Button>

              <Button variant="ghost" size="icon" className="h-8 w-8" onClick={() => setDark((p) => !p)} aria-label="Toggle theme">
                {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </Button>

              <div className="hidden items-center gap-2 border-l pl-3 sm:flex">
                <div className="text-right leading-tight">
                  <p className="text-xs font-semibold">{profile?.full_name ?? authContext?.display_name ?? "Administrator"}</p>
                  <p className="text-[11px] text-muted-foreground">{profile?.role_display_name ?? "Admin"}</p>
                </div>
              </div>

              <Button variant="outline" size="sm" className="h-8 text-xs" onClick={() => void handleLogout()}>
                Logout
              </Button>
            </div>
          </header>

          {helpOpen && (
            <div className="border-b bg-muted/40 px-4 py-2 text-xs text-muted-foreground">
              <strong>Governance Notice:</strong> All administrative operations are server-validated
              and recorded in the append-only audit log.
            </div>
          )}

          <main id="admin-main-content" className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
