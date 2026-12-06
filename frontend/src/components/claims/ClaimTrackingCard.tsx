import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, WifiOff } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR, formatShortDate } from "@/lib/formatters";

export interface CustomerTrackingEvent {
  event_id: string;
  claim_id: string;
  claim_reference: string;
  customer_visible_status: string;
  status_label: string;
  customer_visible_description: string;
  occurred_at: string;
  verified_at: string;
  source: string;
}

export interface CustomerClaimTrackingData {
  claim_id: string;
  claim_reference: string;
  insurance_type: string;
  submitted_at: string | null;
  customer_visible_status: string;
  status_label: string;
  status_description: string;
  last_verified_at: string;
  next_action_required: boolean;
  next_action_description: string | null;
  next_action_route: string | null;
  timeline: CustomerTrackingEvent[];
  verified_decision: {
    decision_reference: string;
    decision_status: string;
    status_label: string;
    customer_facing_explanation: string | null;
    approved_amount_paise: number | null;
    currency: string;
    decided_at: string | null;
    insurer_reference: string | null;
    insurer_status: string | null;
  } | null;
  settlement_summary: {
    settlement_status: string;
    settled_amount_paise: number;
    currency: string;
    settled_at: string | null;
  } | null;
}

export function ClaimTrackingCard({ claimId }: { claimId: string }) {
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [isVisible, setIsVisible] = useState(
    typeof document !== "undefined" ? document.visibilityState === "visible" : true
  );
  const [latestData, setLatestData] = useState<CustomerClaimTrackingData | null>(null);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<string | null>(null);

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    const onVis = () => setIsVisible(document.visibilityState === "visible");
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    document.addEventListener("visibilitychange", onVis);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, []);

  const trackingQuery = useQuery({
    queryKey: ["customer-claim-tracking", claimId],
    queryFn: () => apiRequest<CustomerClaimTrackingData>(`/customer/claims/${claimId}/tracking`),
    refetchInterval: isOnline && isVisible ? 15000 : false,
  });

  useEffect(() => {
    const incoming = trackingQuery.data;
    if (!incoming) return;
    setLatestData((prev) => {
      if (!prev) return incoming;
      const prevTs = new Date(prev.last_verified_at).getTime();
      const nextTs = new Date(incoming.last_verified_at).getTime();
      // Never replace a newer verified status with an older response
      if (Number.isFinite(prevTs) && Number.isFinite(nextTs) && nextTs < prevTs) {
        return prev;
      }
      return incoming;
    });
    setLastRefreshedAt(new Date().toLocaleTimeString());
  }, [trackingQuery.data]);

  const data = latestData ?? trackingQuery.data ?? null;

  if (trackingQuery.isLoading && !data) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Verified Claim Tracking</CardTitle>
          <CardDescription>Loading latest verified claim status...</CardDescription>
        </CardHeader>
      </Card>
    );
  }

  if (!data && trackingQuery.isError) {
    return (
      <Alert variant="destructive">
        <AlertTitle>Unable to load claim tracking</AlertTitle>
        <AlertDescription className="flex items-center justify-between gap-2">
          <span>Please check your connection and try again.</span>
          <Button size="sm" variant="outline" onClick={() => void trackingQuery.refetch()}>
            Retry
          </Button>
        </AlertDescription>
      </Alert>
    );
  }

  if (!data) return null;

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-base">Verified Claim Tracking</CardTitle>
            <CardDescription>
              Last verified: {formatShortDate(data.last_verified_at)}
              {lastRefreshedAt ? ` • Checked at ${lastRefreshedAt}` : ""}
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant="info">{data.status_label}</Badge>
            <Button
              size="sm"
              variant="outline"
              disabled={trackingQuery.isFetching}
              onClick={() => void trackingQuery.refetch()}
            >
              <RefreshCw className="mr-1 h-3.5 w-3.5" aria-hidden="true" />
              Refresh Status
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-4 text-xs">
        {!isOnline && (
          <Alert variant="warning">
            <WifiOff className="h-4 w-4" />
            <AlertTitle>Offline — Live Updates Unavailable</AlertTitle>
            <AlertDescription>
              Displaying last verified status from {formatShortDate(data.last_verified_at)}.
            </AlertDescription>
          </Alert>
        )}

        {trackingQuery.isError && isOnline && (
          <Alert variant="warning">
            <AlertDescription className="flex items-center justify-between gap-2">
              <span>Live refresh failed; showing previously verified status.</span>
              <Button size="sm" variant="outline" onClick={() => void trackingQuery.refetch()}>
                Retry
              </Button>
            </AlertDescription>
          </Alert>
        )}

        <p className="text-muted-foreground">{data.status_description}</p>

        {data.next_action_required && (
          <Alert variant="warning">
            <AlertTitle>Action Required</AlertTitle>
            <AlertDescription className="space-y-1">
              <p>{data.next_action_description}</p>
              {data.next_action_route && (
                <Link className="font-medium underline" to={data.next_action_route}>
                  Complete required action
                </Link>
              )}
            </AlertDescription>
          </Alert>
        )}

        {data.verified_decision && (
          <div className="rounded-md border p-3 space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-semibold">Authorised Decision: {data.verified_decision.status_label}</span>
              <Badge variant="outline">{data.verified_decision.decision_reference}</Badge>
            </div>
            {data.verified_decision.customer_facing_explanation && (
              <p>{data.verified_decision.customer_facing_explanation}</p>
            )}
            {typeof data.verified_decision.approved_amount_paise === "number" && (
              <p className="font-medium">
                Approved Amount: {formatPaiseINR(data.verified_decision.approved_amount_paise)}
              </p>
            )}
            {data.verified_decision.insurer_reference && (
              <p className="text-muted-foreground">
                Insurer Referral Ref: {data.verified_decision.insurer_reference} (
                {data.verified_decision.insurer_status})
              </p>
            )}
          </div>
        )}

        {data.settlement_summary && (
          <div className="rounded-md border p-3 space-y-1">
            <p className="font-semibold">
              Settlement Status: {data.settlement_summary.settlement_status.replaceAll("_", " ")}
            </p>
            <p>
              Net Payable: {formatPaiseINR(data.settlement_summary.settled_amount_paise)}
            </p>
          </div>
        )}

        <div className="space-y-2 border-t pt-3">
          <p className="font-semibold">Verified Status Timeline</p>
          {data.timeline.length === 0 ? (
            <p className="text-muted-foreground">
              Your claim submission is recorded. Further verified updates will appear here as your claim progresses.
            </p>
          ) : (
            <div className="space-y-2">
              {data.timeline.map((ev) => (
                <div key={ev.event_id} className="rounded border p-2">
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className="font-semibold">{ev.status_label}</span>
                    <span className="text-muted-foreground">{formatShortDate(ev.verified_at)}</span>
                  </div>
                  <p className="text-muted-foreground">{ev.customer_visible_description}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
