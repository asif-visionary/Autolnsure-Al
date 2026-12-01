import React, { lazy, Suspense, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ChevronLeft, ChevronRight, LogOut, ShieldCheck, WifiOff, X } from "lucide-react";
import { CustomerHeader } from "@/components/dashboard/CustomerHeader";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { ROLE_NAV_MENUS } from "@/lib/navigation";
import { getRoleDisplayName, normalizeRole } from "@/lib/roles";
import { cn } from "@/lib/utils";
import type { NotificationsPreviewSection } from "@/types/dashboard";

const InsureMateWidget = lazy(() =>
  import("@/components/assistant/InsureMateWidget").then((m) => ({
    default: m.InsureMateWidget,
  }))
);

export function AppShell({
  title,
  avatarUrl,
  notificationsPreview,
  children,
}: {
  title: string;
  avatarUrl?: string | null;
  notificationsPreview?: NotificationsPreviewSection | null;
  children: React.ReactNode;
}) {
  const { authContext, isOffline, signOut } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem("autoinsure_sidebar_collapsed") === "true";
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
        localStorage.setItem("autoinsure_sidebar_collapsed", String(next));
      } catch {
        // Ignore storage errors in private mode
      }
      return next;
    });
  };

  const role = normalizeRole(authContext?.role);
  const navItems = ROLE_NAV_MENUS[role];
  const currentFullPath = `${location.pathname}${location.search}`;

  const isLinkActive = (to: string) =>
    to.includes("?")
      ? currentFullPath === to
      : location.pathname === to ||
        (to === "/customer/dashboard" && location.pathname === "/dashboard");

  const handleLogout = async () => {
    await signOut();
    navigate("/", { replace: true });
  };

  return (
    <div className="min-h-screen overflow-x-hidden bg-background text-foreground">
      <a
        href="#main-content"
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
          You appear to be offline. Changes cannot be saved until connectivity returns.
        </div>
      )}

      <div className="flex min-h-screen">
        {/* Desktop Sidebar */}
        <aside
          className={cn(
            "hidden shrink-0 border-r bg-card transition-[width] duration-150 lg:flex lg:flex-col",
            collapsed ? "w-[72px]" : "w-64"
          )}
        >
          <div className="flex h-16 items-center justify-between border-b px-4">
            <div className="flex items-center gap-2 overflow-hidden">
              <ShieldCheck className="h-6 w-6 shrink-0 text-primary" aria-hidden="true" />
              {!collapsed && <span className="truncate text-lg font-bold tracking-tight">AutoInsure AI</span>}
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
          <nav aria-label={`${getRoleDisplayName(role)} navigation`} className="flex-1 space-y-1 overflow-y-auto p-3">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = isLinkActive(item.to);
              return (
                <div key={item.to} className="space-y-0.5">
                  <Link
                    to={item.to}
                    title={collapsed ? item.label : undefined}
                    className={cn(
                      "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                      active
                        ? "bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                      collapsed && "justify-center px-2"
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </Link>
                  {!collapsed && item.children && (
                    <div className="ml-6 space-y-0.5 border-l pl-2.5">
                      {item.children.map((child) => (
                        <Link
                          key={child.to}
                          to={child.to}
                          className={cn(
                            "block rounded px-2 py-1 text-xs transition-colors",
                            isLinkActive(child.to)
                              ? "font-semibold text-primary"
                              : "text-muted-foreground hover:bg-secondary hover:text-foreground"
                          )}
                        >
                          {child.label}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </nav>
          <div className="border-t p-3">
            {!collapsed && (
              <div className="mb-3 text-xs text-muted-foreground">
                <p className="truncate font-medium text-foreground">
                  {authContext?.display_name || authContext?.email || "Customer"}
                </p>
                <div className="mt-1 flex items-center gap-1.5">
                  <Badge variant="outline">{authContext?.role || "customer"}</Badge>
                  {authContext?.aal === "aal2" && <Badge variant="success">MFA</Badge>}
                </div>
              </div>
            )}
            <Button
              variant="outline"
              size="sm"
              className="w-full"
              onClick={handleLogout}
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
              {!collapsed && <span>Sign out</span>}
            </Button>
          </div>
        </aside>

        {/* Mobile / Tablet Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div
              className="fixed inset-0 bg-black/40"
              onClick={() => setMobileOpen(false)}
              aria-hidden="true"
            />
            <aside className="relative z-10 flex w-64 flex-col bg-card shadow-xl">
              <div className="flex h-16 items-center justify-between border-b px-4">
                <span className="font-bold">AutoInsure AI</span>
                <Button
                  variant="ghost"
                  size="icon"
                  aria-label="Close navigation menu"
                  onClick={() => setMobileOpen(false)}
                >
                  <X className="h-5 w-5" />
                </Button>
              </div>
              <nav aria-label="Mobile navigation" className="flex-1 space-y-1 overflow-y-auto p-4">
                {navItems.map((item) => {
                  const Icon = item.icon;
                  const active = isLinkActive(item.to);
                  return (
                    <div key={item.to} className="space-y-0.5">
                      <Link
                        to={item.to}
                        onClick={() => setMobileOpen(false)}
                        className={cn(
                          "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium",
                          active ? "bg-primary text-primary-foreground" : "hover:bg-secondary"
                        )}
                      >
                        <Icon className="h-4 w-4" aria-hidden="true" />
                        {item.label}
                      </Link>
                      {item.children && (
                        <div className="ml-6 space-y-0.5 border-l pl-2.5">
                          {item.children.map((child) => (
                            <Link
                              key={child.to}
                              to={child.to}
                              onClick={() => setMobileOpen(false)}
                              className="block rounded px-2 py-1 text-xs text-muted-foreground hover:bg-secondary hover:text-foreground"
                            >
                              {child.label}
                            </Link>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </nav>
              <div className="border-t p-4">
                <Button variant="outline" size="sm" className="w-full" onClick={handleLogout}>
                  <LogOut className="h-4 w-4" aria-hidden="true" />
                  Sign out
                </Button>
              </div>
            </aside>
          </div>
        )}

        {/* Main Content Area */}
        <div className="flex min-w-0 flex-1 flex-col">
          <CustomerHeader
            title={title}
            dark={dark}
            onToggleDark={() => setDark((d) => !d)}
            onOpenMobileMenu={() => setMobileOpen(true)}
            avatarUrl={avatarUrl}
            notificationsPreview={notificationsPreview}
          />

          <main id="main-content" className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
            {authContext && !authContext.email_verified && (
              <Alert variant="warning" className="mb-6">
                <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    Verify your email address to unlock policy linking and full account features.
                  </span>
                  <Button asChild size="sm" variant="outline">
                    <Link to="/verify-email">Verify Email</Link>
                  </Button>
                </AlertDescription>
              </Alert>
            )}
            {authContext && authContext.email_verified && !authContext.onboarding_completed && (
              <Alert variant="info" className="mb-6">
                <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    Complete your customer onboarding (Step {authContext.onboarding_step} of 5) to
                    activate full portal access.
                  </span>
                  <Button asChild size="sm">
                    <Link to="/onboarding">Resume Onboarding</Link>
                  </Button>
                </AlertDescription>
              </Alert>
            )}
            {children}
          </main>
        </div>
      </div>
      {role === "customer" && (
        <Suspense fallback={null}>
          <InsureMateWidget />
        </Suspense>
      )}
    </div>
  );
}
