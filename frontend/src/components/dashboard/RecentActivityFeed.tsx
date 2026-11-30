import { Link } from "react-router-dom";
import {
  Activity,
  Bell,
  Car,
  CreditCard,
  FileCheck2,
  FileText,
  Image as ImageIcon,
  LifeBuoy,
  ShieldCheck,
  UserCog,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/StateBlocks";
import type { CustomerActivityItem } from "@/types/dashboard";

const EVENT_ICON: Record<string, React.ComponentType<{ className?: string }>> = {
  profile_updated: UserCog,
  avatar_updated: ImageIcon,
  avatar_removed: ImageIcon,
  phone_verified: ShieldCheck,
  onboarding_completed: ShieldCheck,
  vehicle_registered: Car,
  policy_linked: FileCheck2,
  claim_submitted: FileText,
  document_uploaded: FileText,
  claim_status_changed: Activity,
  premium_payment_recorded: CreditCard,
  renewal_reminder_generated: Bell,
  support_ticket_created: LifeBuoy,
  complaint_status_updated: LifeBuoy,
};

export function RecentActivityFeed({
  items,
  hasMore = false,
  loadingMore = false,
  onLoadMore,
}: {
  items: CustomerActivityItem[];
  hasMore?: boolean;
  loadingMore?: boolean;
  onLoadMore?: () => void;
}) {
  if (items.length === 0) {
    return (
      <EmptyState
        icon={Activity}
        title="No recent account activity yet"
        description="Updates to your profile, verified policies, vehicles, and claims will appear here."
      />
    );
  }

  return (
    <div className="space-y-3">
      <ul className="divide-y rounded-lg border bg-card">
        {items.map((item) => {
          const Icon = EVENT_ICON[item.event_type] ?? Activity;
          const timeText = new Date(item.created_at).toLocaleString(undefined, {
            month: "short",
            day: "numeric",
            hour: "2-digit",
            minute: "2-digit",
          });
          return (
            <li
              key={item.activity_id}
              className="flex items-start justify-between gap-3 px-4 py-3 text-sm"
            >
              <div className="flex items-start gap-3">
                <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <div>
                  <p className="text-sm text-foreground">{item.description}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <Badge variant="outline" className="text-[10px]">
                      {item.event_type.replaceAll("_", " ")}
                    </Badge>
                    <span>{timeText}</span>
                  </div>
                </div>
              </div>
              {item.target_route && (
                <Link
                  to={item.target_route}
                  className="shrink-0 text-xs font-medium text-primary hover:underline"
                >
                  View
                </Link>
              )}
            </li>
          );
        })}
      </ul>
      {hasMore && onLoadMore && (
        <div className="flex justify-center">
          <Button variant="outline" size="sm" onClick={onLoadMore} disabled={loadingMore}>
            {loadingMore ? "Loading older events..." : "Load More Activity"}
          </Button>
        </div>
      )}
    </div>
  );
}
