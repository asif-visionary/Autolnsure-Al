import { Link } from "react-router-dom";
import {
  ArrowRight,
  Bot,
  Car,
  CreditCard,
  FileCheck2,
  FilePlus2,
  FolderOpen,
  LifeBuoy,
  Lock,
  SearchCheck,
  UserCog,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import type { QuickActionItem } from "@/types/dashboard";

const ICON_MAP: Record<string, React.ComponentType<{ className?: string }>> = {
  manage_profile: UserCog,
  view_policies: FileCheck2,
  security_settings: Lock,
  view_vehicles: Car,
  submit_claim: FilePlus2,
  track_claims: SearchCheck,
  pay_premium: CreditCard,
  view_documents: FolderOpen,
  open_insuremate: Bot,
  contact_support: LifeBuoy,
};

export function QuickActionCard({ action }: { action: QuickActionItem }) {
  const Icon = ICON_MAP[action.action_id] ?? FileCheck2;

  if (!action.available) {
    return (
      <div
        aria-disabled="true"
        className="flex flex-col justify-between rounded-lg border border-dashed bg-muted/30 p-4 opacity-80"
      >
        <div>
          <div className="flex items-center justify-between gap-2">
            <Icon className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            <Badge variant="outline" className="text-[10px]">
              Scheduled
            </Badge>
          </div>
          <p className="mt-2.5 text-sm font-medium text-foreground">{action.label}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {action.disabled_reason || "Not yet enabled for this phase."}
          </p>
        </div>
      </div>
    );
  }

  return (
    <Link
      to={action.route}
      className="group flex flex-col justify-between rounded-lg border bg-card p-4 transition-colors hover:border-primary hover:bg-primary/[0.03]"
    >
      <div>
        <div className="flex items-center justify-between gap-2">
          <Icon className="h-4 w-4 text-primary" aria-hidden="true" />
          <ArrowRight
            className="h-3.5 w-3.5 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary"
            aria-hidden="true"
          />
        </div>
        <p className="mt-2.5 text-sm font-semibold text-foreground">{action.label}</p>
        <p className="mt-1 text-xs text-muted-foreground">{action.description}</p>
      </div>
    </Link>
  );
}
