import { Link } from "react-router-dom";
import { AlertTriangle, CalendarClock, Clock } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { RenewalReminderItem } from "@/types/dashboard";

const CATEGORY_STYLE: Record<
  string,
  { label: string; variant: "destructive" | "warning" | "info" | "outline" }
> = {
  expired: { label: "Expired", variant: "destructive" },
  due_today: { label: "Expires Today", variant: "destructive" },
  urgent: { label: "Urgent", variant: "warning" },
  upcoming: { label: "Upcoming", variant: "info" },
  expiry_unavailable: { label: "Date Missing", variant: "outline" },
};

export function RenewalReminderCard({ reminder }: { reminder: RenewalReminderItem }) {
  const badge = CATEGORY_STYLE[reminder.reminder_category] ?? {
    label: reminder.reminder_status,
    variant: "outline" as const,
  };
  const expiryText = reminder.expiry_date
    ? new Date(reminder.expiry_date).toLocaleDateString()
    : "Unavailable";

  return (
    <div className="flex flex-col justify-between gap-3 rounded-lg border bg-card p-3.5 sm:flex-row sm:items-center">
      <div className="space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          {reminder.reminder_category === "urgent" ||
          reminder.reminder_category === "due_today" ||
          reminder.reminder_category === "expired" ? (
            <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" aria-hidden="true" />
          ) : (
            <CalendarClock className="h-4 w-4 text-primary shrink-0" aria-hidden="true" />
          )}
          <span className="text-sm font-semibold">{reminder.vehicle_display}</span>
          <Badge variant={badge.variant}>{reminder.reminder_status}</Badge>
        </div>
        <p className="text-xs text-muted-foreground">
          {reminder.provider_name} &middot;{" "}
          <span className="font-mono">{reminder.masked_policy_number}</span> &middot; Expiry:{" "}
          <span className="font-medium text-foreground">{expiryText}</span>
        </p>
        {reminder.unavailable_reason && (
          <p className="flex items-center gap-1 text-[11px] text-muted-foreground">
            <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
            {reminder.unavailable_reason}
          </p>
        )}
      </div>

      {reminder.action_available && reminder.action_route ? (
        <Button asChild size="sm" variant="default">
          <Link to={reminder.action_route}>Renew Policy</Link>
        </Button>
      ) : (
        <Button size="sm" variant="outline" disabled title={reminder.unavailable_reason || "Unavailable"}>
          Renewal Checkout Unavailable
        </Button>
      )}
    </div>
  );
}
