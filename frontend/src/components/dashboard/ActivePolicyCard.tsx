import { Car, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import type { ActivePolicySummaryItem } from "@/types/dashboard";

const SOURCE_BADGE: Record<string, { label: string; variant: "success" | "warning" | "info" | "outline" }> = {
  verified_existing: { label: "Verified Existing", variant: "success" },
  partner_live: { label: "Partner Live", variant: "success" },
  demonstration_sandbox: { label: "Sandbox Demo", variant: "warning" },
  unverified_manual: { label: "Unverified / Pending", variant: "outline" },
};

const STATUS_BADGE: Record<string, { label: string; variant: "success" | "warning" | "destructive" | "info" | "outline" }> = {
  active: { label: "Active", variant: "success" },
  expiring_soon: { label: "Expiring Soon", variant: "warning" },
  pending_verification: { label: "Pending Verification", variant: "info" },
  expired: { label: "Expired", variant: "destructive" },
  cancelled: { label: "Cancelled", variant: "outline" },
  suspended: { label: "Suspended", variant: "destructive" },
  lapsed: { label: "Lapsed", variant: "destructive" },
};

export function ActivePolicyCard({ policy }: { policy: ActivePolicySummaryItem }) {
  const sourceBadge = SOURCE_BADGE[policy.source_type] ?? {
    label: policy.source_type,
    variant: "outline" as const,
  };
  const statusBadge = STATUS_BADGE[policy.customer_visible_status] ?? {
    label: policy.customer_visible_status,
    variant: "outline" as const,
  };

  const startStr = new Date(policy.start_date).toLocaleDateString();
  const expiryStr = policy.expiry_date
    ? new Date(policy.expiry_date).toLocaleDateString()
    : "Unavailable";

  const coverageHeadline =
    policy.coverage_summary && typeof policy.coverage_summary.headline === "string"
      ? policy.coverage_summary.headline
      : policy.policy_type.replace("_", " ");

  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
              <span className="font-semibold text-sm">{policy.provider_name}</span>
              <span className="font-mono text-xs text-muted-foreground">
                {policy.masked_policy_number}
              </span>
            </div>
            <p className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground">
              <Car className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{policy.vehicle_display}</span>
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Badge variant={statusBadge.variant}>{statusBadge.label}</Badge>
            <Badge variant={sourceBadge.variant}>{sourceBadge.label}</Badge>
          </div>
        </div>

        <div className="mt-3 grid grid-cols-2 gap-2 border-t pt-3 text-xs sm:grid-cols-4">
          <div>
            <p className="text-muted-foreground">Policy Type</p>
            <p className="font-medium capitalize">{policy.policy_type.replace("_", " ")}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Coverage</p>
            <p className="font-medium capitalize truncate">{coverageHeadline}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Start Date</p>
            <p className="font-medium">{startStr}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Expiry Date</p>
            <p className="font-medium">{expiryStr}</p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
