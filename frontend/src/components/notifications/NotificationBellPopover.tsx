import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiRequest } from "@/lib/api";

interface SystemNotificationItem {
  id: string;
  portal_scope: string;
  category: string;
  severity: string;
  title: string;
  body: string;
  action_url: string | null;
  is_read: boolean;
  created_at: string;
}

interface SystemNotificationListResponse {
  unread_count: number;
  items: SystemNotificationItem[];
}

export function NotificationBellPopover() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);

  const feedQuery = useQuery<SystemNotificationListResponse>({
    queryKey: ["system-notifications-bell"],
    queryFn: () => apiRequest<SystemNotificationListResponse>("/notifications?limit=15"),
    refetchInterval: 30_000,
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/notifications/${id}/read`, { method: "PATCH" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["system-notifications-bell"] });
    },
  });

  const markAllMutation = useMutation({
    mutationFn: () => apiRequest("/notifications/read-all", { method: "PATCH" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["system-notifications-bell"] });
    },
  });

  const unread = feedQuery.data?.unread_count ?? 0;
  const items = feedQuery.data?.items ?? [];

  return (
    <div className="relative">
      <Button
        variant="ghost"
        size="icon"
        aria-label="Open notifications"
        onClick={() => setOpen((v) => !v)}
        className="relative"
      >
        <Bell className="h-4 w-4" />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </Button>

      {open && (
        <div
          role="dialog"
          aria-label="Notifications dropdown"
          className="absolute right-0 z-50 mt-2 w-80 rounded-xl border bg-white p-3 shadow-xl dark:bg-slate-900"
        >
          <div className="flex items-center justify-between border-b pb-2">
            <span className="text-sm font-semibold">Notifications ({unread} unread)</span>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => markAllMutation.mutate()}
              disabled={unread === 0}
            >
              <CheckCheck className="mr-1 h-3.5 w-3.5" />
              Mark all read
            </Button>
          </div>
          <div className="mt-2 max-h-72 space-y-2 overflow-y-auto">
            {items.length === 0 ? (
              <p className="py-4 text-center text-xs text-muted-foreground">
                No notifications yet.
              </p>
            ) : (
              items.map((n) => (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => {
                    if (!n.is_read) markReadMutation.mutate(n.id);
                  }}
                  className={`w-full rounded-lg border p-2 text-left text-xs transition ${
                    n.is_read ? "opacity-70" : "border-blue-300 bg-blue-50/40 dark:bg-blue-950/20"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <strong className="truncate">{n.title}</strong>
                    <Badge variant="outline" className="text-[10px]">
                      {n.severity}
                    </Badge>
                  </div>
                  <p className="mt-1 line-clamp-2 text-muted-foreground">{n.body}</p>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
