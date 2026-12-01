import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, LifeBuoy, LogOut, Menu, Moon, Settings, ShieldCheck, Sun, User } from "lucide-react";
import { CustomerAvatar } from "@/components/CustomerAvatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/contexts/AuthContext";
import { getRoleDisplayName } from "@/lib/roles";
import type { NotificationsPreviewSection } from "@/types/dashboard";

export function CustomerHeader({
  title,
  dark,
  onToggleDark,
  onOpenMobileMenu,
  avatarUrl,
  notificationsPreview,
}: {
  title: string;
  dark: boolean;
  onToggleDark: () => void;
  onOpenMobileMenu: () => void;
  avatarUrl?: string | null;
  notificationsPreview?: NotificationsPreviewSection | null;
}) {
  const { authContext, signOut } = useAuth();
  const navigate = useNavigate();
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const actionsRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setNotifOpen(false);
        setProfileMenuOpen(false);
      }
    };
    const onPointerDown = (e: MouseEvent) => {
      if (actionsRef.current && !actionsRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, []);

  const unreadCount = notificationsPreview?.unread_count ?? 0;

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b bg-card/95 px-4 backdrop-blur lg:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </Button>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="truncate text-lg font-semibold">{title}</h1>
            {(authContext?.email?.endsWith("@autoinsure.demo") ||
              authContext?.email?.startsWith("demo.") ||
              authContext?.display_name?.includes("(Demo)")) && (
              <Badge variant="outline" className="border-amber-500/60 text-amber-700 dark:text-amber-400">
                Demo Account
              </Badge>
            )}
          </div>
          {authContext?.display_name && (
            <p className="hidden truncate text-xs text-muted-foreground sm:block">
              Signed in as {authContext.display_name} ({authContext.role})
            </p>
          )}
        </div>
      </div>

      <div ref={actionsRef} className="relative flex items-center gap-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={onToggleDark}
          aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
        >
          {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </Button>

        {/* Notifications Preview Popover */}
        <div className="relative">
          <Button
            variant="ghost"
            size="icon"
            aria-label={`Notifications (${unreadCount} unread)`}
            aria-expanded={notifOpen}
            onClick={() => {
              setNotifOpen((o) => !o);
              setProfileMenuOpen(false);
            }}
          >
            <Bell className="h-4 w-4" />
            {unreadCount > 0 && (
              <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-primary-foreground">
                {unreadCount > 9 ? "9+" : unreadCount}
              </span>
            )}
          </Button>

          {notifOpen && (
            <div
              role="dialog"
              aria-label="Recent notifications"
              className="absolute right-0 mt-2 w-80 rounded-lg border bg-card p-3 shadow-lg z-50"
            >
              <div className="mb-2 flex items-center justify-between">
                <span className="text-xs font-semibold">Notifications</span>
                <Badge variant={unreadCount > 0 ? "info" : "outline"}>{unreadCount} unread</Badge>
              </div>
              {notificationsPreview?.items && notificationsPreview.items.length > 0 ? (
                <ul className="space-y-2 max-h-60 overflow-y-auto text-xs">
                  {notificationsPreview.items.slice(0, 4).map((n) => (
                    <li key={n.notification_id} className="rounded border p-2">
                      <p className="font-medium text-foreground">{n.title}</p>
                      <p className="line-clamp-2 text-muted-foreground">{n.description}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="py-4 text-center text-xs text-muted-foreground">
                  {notificationsPreview
                    ? "No recent notifications."
                    : "Notifications preview unavailable."}
                </p>
              )}
              <div className="mt-2 border-t pt-2 text-right">
                <Link
                  to="/dashboard#notifications"
                  onClick={() => setNotifOpen(false)}
                  className="text-xs font-medium text-primary hover:underline"
                >
                  View in dashboard
                </Link>
              </div>
            </div>
          )}
        </div>

        {/* Profile Menu */}
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setProfileMenuOpen((o) => !o);
              setNotifOpen(false);
            }}
            aria-label="Open customer profile menu"
            aria-expanded={profileMenuOpen}
            className="flex items-center gap-2 rounded-full border p-0.5 pr-2 hover:bg-muted/60"
          >
            <CustomerAvatar
              name={authContext?.display_name}
              email={authContext?.email}
              avatarUrl={avatarUrl}
              size="sm"
            />
            <span className="hidden max-w-[110px] truncate text-xs font-medium sm:inline">
              {authContext?.display_name || "Customer"}
            </span>
          </button>

          {profileMenuOpen && (
            <div
              role="menu"
              className="absolute right-0 mt-2 w-56 rounded-lg border bg-card p-1.5 shadow-lg z-50 text-xs"
            >
              <div className="border-b px-2.5 py-2">
                <p className="truncate font-semibold text-foreground">
                  {authContext?.display_name || "Customer"}
                </p>
                <p className="truncate text-muted-foreground">{authContext?.email}</p>
                <Badge variant="outline" className="mt-1.5 text-[10px]">
                  {getRoleDisplayName(authContext?.role)}
                </Badge>
              </div>
              <Link
                role="menuitem"
                to="/profile"
                onClick={() => setProfileMenuOpen(false)}
                className="mt-1 flex items-center gap-2 rounded px-2.5 py-2 hover:bg-muted"
              >
                <User className="h-3.5 w-3.5" aria-hidden="true" />
                My Profile
              </Link>
              <Link
                role="menuitem"
                to="/settings/security"
                onClick={() => setProfileMenuOpen(false)}
                className="flex items-center gap-2 rounded px-2.5 py-2 hover:bg-muted"
              >
                <Settings className="h-3.5 w-3.5" aria-hidden="true" />
                Account Settings
              </Link>
              <Link
                role="menuitem"
                to="/notifications"
                onClick={() => setProfileMenuOpen(false)}
                className="flex items-center gap-2 rounded px-2.5 py-2 hover:bg-muted"
              >
                <Bell className="h-3.5 w-3.5" aria-hidden="true" />
                Notifications
              </Link>
              <Link
                role="menuitem"
                to="/support"
                onClick={() => setProfileMenuOpen(false)}
                className="flex items-center gap-2 rounded px-2.5 py-2 hover:bg-muted"
              >
                <LifeBuoy className="h-3.5 w-3.5" aria-hidden="true" />
                Help and Support
              </Link>
              <Link
                role="menuitem"
                to="/privacy"
                onClick={() => setProfileMenuOpen(false)}
                className="flex items-center gap-2 rounded px-2.5 py-2 hover:bg-muted"
              >
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Privacy &amp; Data
              </Link>
              <button
                role="menuitem"
                type="button"
                onClick={async () => {
                  setProfileMenuOpen(false);
                  await signOut();
                  navigate("/", { replace: true });
                }}
                className="flex w-full items-center gap-2 rounded px-2.5 py-2 text-left text-destructive hover:bg-destructive/10"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                Log Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
