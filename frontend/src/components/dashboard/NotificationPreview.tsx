import { Link } from "react-router-dom";
import { Bell, Check, CheckCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, SectionErrorState } from "@/components/ui/StateBlocks";
import type { NotificationsPreviewSection } from "@/types/dashboard";

export function NotificationPreview({
  section,
  unavailableMessage,
  onMarkRead,
  markingId,
  onRetry,
}: {
  section: NotificationsPreviewSection | null;
  unavailableMessage?: string;
  onMarkRead: (notificationId: string) => void;
  markingId?: string | null;
  onRetry?: () => void;
}) {
  if (unavailableMessage || !section) {
    return (
      <SectionErrorState
        title="Notifications preview unavailable"
        message={unavailableMessage || "Could not load your latest notifications."}
        onRetry={onRetry}
      />
    );
  }

  if (section.items.length === 0) {
    return (
      <EmptyState
        icon={Bell}
        title="No notifications"
        description="You are all caught up. Policy renewal and claim status updates will appear here."
      />
    );
  }

  return (
    <div className="space-y-2.5">
      {section.items.map((item) => {
        const unread = item.read_status === "unread";
        const timeStr = new Date(item.created_at).toLocaleString(undefined, {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        });

        return (
          <div
            key={item.notification_id}
            className={`rounded-lg border p-3.5 transition-colors ${
              unread ? "border-primary/40 bg-primary/[0.03]" : "bg-card"
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-sm font-semibold">{item.title}</span>
                  {unread && <Badge variant="info">Unread</Badge>}
                </div>
                <p className="text-xs text-muted-foreground">{item.description}</p>
                <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
                  <span>{timeStr}</span>
                  {item.action_url && (
                    <Link to={item.action_url} className="font-medium text-primary hover:underline">
                      Open
                    </Link>
                  )}
                </div>
              </div>

              {unread ? (
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={markingId === item.notification_id}
                  onClick={() => onMarkRead(item.notification_id)}
                  aria-label={`Mark notification ${item.title} as read`}
                >
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  {markingId === item.notification_id ? "Saving..." : "Mark read"}
                </Button>
              ) : (
                <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
                  <CheckCheck className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                  Read
                </span>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
