import React, { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Bell,
  ChevronLeft,
  ChevronRight,
  HelpCircle,
  LogOut,
  Menu,
  Moon,
  Search,
  ShieldCheck,
  Sun,
  WifiOff,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAuth } from "@/contexts/AuthContext";
import { STAFF_SIDEBAR_ITEMS } from "@/lib/navigation";
import { getRoleDisplayName } from "@/lib/roles";
import { cn } from "@/lib/utils";
import type { StaffProfileData } from "@/types/staff";

interface StaffLayoutProps {
  title: string;
  staffProfile: StaffProfileData | null;
  unreadNotificationsCount?: number;
  globalSearch?: string;
  onGlobalSearchChange?: (value: string) => void;
  children: React.ReactNode;
}

export function StaffLayout({
  title,
  staffProfile,
  unreadNotificationsCount = 0,
  globalSearch = "",
  onGlobalSearchChange,
  children,
}: StaffLayoutProps) {
  const { authContext, isOffline, signOut } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem("autoinsure_staff_sidebar_collapsed") === "true";
    } catch {
      return false;
    }
  });
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("autoinsure_staff_sidebar_collapsed", String(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  };

  const permissions = new Set(staffProfile?.permissions ?? []);
  const visibleItems = STAFF_SIDEBAR_ITEMS.filter(
    (item) => !item.requiredPermission || permissions.has(item.requiredPermission)
  );

  const handleLogout = async () => {
    await signOut();
    navigate("/staff/login", { replace: true });
  };

  const roleLabel =
    staffProfile?.role_display_name ?? getRoleDisplayName(authContext?.role);
  const departmentLabel = staffProfile?.department_name ?? "Operations";

  return (
    <div className="min-h-screen overflow-x-hidden bg-background text-foreground">
      <a
        href="#staff-main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-primary focus:px-4 focus:py-2 focus:text-primary-foreground"
      >
        Skip to content
      </a>

      {isOffline && (
        <div
          role="status"
          aria-live="assertive"
          className="flex items-center justify-center gap-2 bg-amber-600 px-4 py-2 text-xs font-medium text-white"
        >
          <WifiOff className="h-4 w-4" aria-hidden="true" />
          Offline mode detected. Staff actions cannot be saved until connectivity returns.
        </div>
      )}

      <div className="flex min-h-screen">
        {/* Desktop Collapsible Sidebar */}
        <aside
          className={cn(
            "hidden shrink-0 border-r bg-card transition-[width] duration-150 lg:flex lg:flex-col",
            collapsed ? "w-[72px]" : "w-64"
          )}
        >
          <div className="flex h-14 items-center justify-between border-b px-3">
            <div className="flex items-center gap-2 overflow-hidden">
              <ShieldCheck className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
              {!collapsed && (
                <div className="truncate">
                  <span className="text-sm font-bold tracking-tight">AutoInsure Staff</span>
                </div>
              )}
            </div>
            <Button
              variant="ghost"
              size="icon"
              onClick={toggleCollapsed}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="h-8 w-8"
            >
              {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
            </Button>
          </div>

          <nav aria-label="Staff Portal Navigation" className="flex-1 space-y-1 overflow-y-auto p-2.5">
            {visibleItems.map((item) => {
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
                      ? "bg-primary text-primary-foreground"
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

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-40 flex lg:hidden">
            <div
              className="fixed inset-0 bg-black/50"
              onClick={() => setMobileOpen(false)}
              aria-hidden="true"
            />
            <aside className="relative z-50 flex w-64 flex-col bg-card shadow-xl">
              <div className="flex h-14 items-center justify-between border-b px-4">
                <span className="text-sm font-bold">AutoInsure Staff</span>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation menu"
                >
                  <X className="h-4 w-4" />
                </Button>
              </div>
              <nav aria-label="Mobile Staff Navigation" className="flex-1 space-y-1 overflow-y-auto p-3">
                {visibleItems.map((item) => {
                  const Icon = item.icon;
                  const active = location.pathname === item.to;
                  return (
                    <Link
                      key={item.key}
                      to={item.to}
                      onClick={() => setMobileOpen(false)}
                      className={cn(
                        "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium",
                        active
                          ? "bg-primary text-primary-foreground"
                          : "text-muted-foreground hover:bg-muted hover:text-foreground"
                      )}
                    >
                      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </nav>
            </aside>
          </div>
        )}

        {/* Main Content Column */}
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Compact Top Navigation */}
          <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b bg-card/95 px-4 backdrop-blur">
            <div className="flex min-w-0 items-center gap-3">
              <Button
                variant="ghost"
                size="icon"
                className="lg:hidden"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
              >
                <Menu className="h-5 w-5" />
              </Button>
              <h1 className="truncate text-base font-semibold sm:text-lg">{title}</h1>
            </div>

            <div className="flex items-center gap-2">
              {onGlobalSearchChange && (
                <div className="relative hidden md:block">
                  <Search
                    className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <Input
                    type="search"
                    value={globalSearch}
                    onChange={(e) => onGlobalSearchChange(e.target.value)}
                    placeholder="Search ref, claim, task..."
                    aria-label="Global staff search"
                    className="h-8 w-52 pl-8 text-xs lg:w-64"
                  />
                </div>
              )}

              <Link
                to="/staff/notifications"
                className="relative inline-flex h-8 w-8 items-center justify-center rounded-md border hover:bg-muted"
                aria-label="Staff notifications"
              >
                <Bell className="h-4 w-4" aria-hidden="true" />
                {unreadNotificationsCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-bold text-destructive-foreground">
                    {unreadNotificationsCount}
                  </span>
                )}
              </Link>

              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8"
                onClick={() => setHelpOpen((prev) => !prev)}
                aria-label="Staff portal help"
              >
                <HelpCircle className="h-4 w-4" />
              </Button>

              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8"
                onClick={() => setDark((prev) => !prev)}
                aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
              >
                {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </Button>

              <div className="hidden items-center gap-2 border-l pl-3 sm:flex">
                <div className="text-right leading-tight">
                  <p className="text-xs font-semibold">
                    {staffProfile?.full_name ?? authContext?.display_name ?? "Staff Member"}
                  </p>
                  <p className="text-[11px] text-muted-foreground">
                    {roleLabel} • {departmentLabel}
                  </p>
                </div>
                <Badge variant="secondary" className="text-[10px]">
                  {staffProfile?.employee_code ?? "STAFF"}
                </Badge>
              </div>

              <Button
                variant="outline"
                size="sm"
                className="h-8 text-xs"
                onClick={() => void handleLogout()}
              >
                Logout
              </Button>
            </div>
          </header>

          {helpOpen && (
            <div className="border-b bg-muted/40 px-4 py-2 text-xs text-muted-foreground">
              <strong>Operations Help:</strong> All actions are logged in the immutable audit trail.
              AI Copilot &amp; ML predictions are advisory only—human staff retain 100% decision authority.
            </div>
          )}

          <main id="staff-main-content" className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
