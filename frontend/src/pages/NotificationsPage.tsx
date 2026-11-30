import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck, Info, Settings2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import type {
  NotificationCenterPayload,
  NotificationDetailPayload,
  NotificationPreferencePayload,
} from "@/types/phase9";

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const centerQuery = useQuery({
    queryKey: ["phase9-notifications", unreadOnly],
    queryFn: () =>
      apiRequest<NotificationCenterPayload>(
        `/customer/notifications?unread_only=${unreadOnly ? "true" : "false"}`
      ),
  });

  const prefsQuery = useQuery({
    queryKey: ["phase9-notification-prefs"],
    queryFn: () => apiRequest<NotificationPreferencePayload>("/customer/notifications/preferences"),
  });

  const detailQuery = useQuery({
    queryKey: ["phase9-notification-detail", selectedId],
    queryFn: () => apiRequest<NotificationDetailPayload>(`/customer/notifications/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const markReadMutation = useMutation({
    mutationFn: (id: string) => apiRequest(`/customer/notifications/${id}/read`, { method: "PATCH" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["phase9-notifications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const markAllMutation = useMutation({
    mutationFn: () =>
      apiRequest<{ marked_count: number }>("/customer/notifications/mark-all-read", {
        method: "POST",
      }),
    onSuccess: (res) => {
      setStatusMessage(`Marked ${res.marked_count} notification(s) as read.`);
      void queryClient.invalidateQueries({ queryKey: ["phase9-notifications"] });
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const updatePrefMutation = useMutation({
    mutationFn: (patch: Partial<NotificationPreferencePayload>) =>
      apiRequest<NotificationPreferencePayload>("/customer/notifications/preferences", {
        method: "PATCH",
        body: JSON.stringify(patch),
      }),
    onSuccess: () => {
      setStatusMessage("Communication preferences updated.");
      void queryClient.invalidateQueries({ queryKey: ["phase9-notification-prefs"] });
    },
  });

  const prefs = prefsQuery.data;

  return (
    <AppShell title="Notifications & Channel Preferences">
      <div className="space-y-6">
        {statusMessage && (
          <Alert>
            <Info className="h-4 w-4" />
            <AlertTitle>Updated</AlertTitle>
            <AlertDescription>{statusMessage}</AlertDescription>
          </Alert>
        )}

        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader className="flex flex-row items-center justify-between gap-4">
              <div>
                <CardTitle className="flex items-center gap-2">
                  <Bell className="h-5 w-5" />
                  Notification Inbox
                </CardTitle>
                <CardDescription>
                  Unread: {centerQuery.data?.unread_count ?? 0} of{" "}
                  {centerQuery.data?.total_count ?? 0}
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant={unreadOnly ? "default" : "outline"}
                  size="sm"
                  onClick={() => setUnreadOnly((v) => !v)}
                >
                  {unreadOnly ? "Showing Unread" : "Show Unread Only"}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => markAllMutation.mutate()}
                  disabled={markAllMutation.isPending}
                >
                  <CheckCheck className="mr-1.5 h-4 w-4" />
                  Mark All Read
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              {centerQuery.isLoading && (
                <p className="text-sm text-muted-foreground">Loading notifications...</p>
              )}
              {!centerQuery.isLoading && (centerQuery.data?.items.length ?? 0) === 0 && (
                <p className="text-sm text-muted-foreground">
                  No notifications match the current filter.
                </p>
              )}
              {centerQuery.data?.items.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-lg border p-4 transition-colors ${
                    item.read_at ? "bg-background" : "border-primary/40 bg-primary/5"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-medium">{item.title}</span>
                        <Badge variant="outline">{item.channel}</Badge>
                        {!item.read_at && <Badge>Unread</Badge>}
                      </div>
                      <p className="text-sm text-muted-foreground">{item.body}</p>
                      {item.why_received_reason && (
                        <p className="text-xs text-muted-foreground">
                          Why received: {item.why_received_reason}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setSelectedId(item.id)}
                      >
                        Details
                      </Button>
                      {!item.read_at && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => markReadMutation.mutate(item.id)}
                        >
                          Mark Read
                        </Button>
                      )}
                    </div>
                  </div>
                </div>
              ))}

              {detailQuery.data && (
                <div className="mt-4 rounded-lg border bg-muted/30 p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <h4 className="font-medium">
                      Delivery & Provenance: {detailQuery.data.notification.title}
                    </h4>
                    <Button variant="ghost" size="sm" onClick={() => setSelectedId(null)}>
                      Close
                    </Button>
                  </div>
                  <p className="text-sm text-muted-foreground">
                    {detailQuery.data.why_received_reason}
                  </p>
                  {detailQuery.data.delivery_attempts.length > 0 && (
                    <div className="text-xs space-y-1">
                      {detailQuery.data.delivery_attempts.map((a) => (
                        <div key={a.id} className="flex items-center gap-2">
                          <Badge variant="outline">{a.channel}</Badge>
                          <span>{a.provider_name}</span>
                          <Badge variant="secondary">{a.status}</Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Settings2 className="h-5 w-5" />
                Channel & Topic Preferences
              </CardTitle>
              <CardDescription>
                Control how AutoInsure AI contacts you. Unconfigured external channels are shown honestly.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <h4 className="text-sm font-medium">Channel Availability</h4>
                {(prefs?.channel_availability ?? centerQuery.data?.channel_availability ?? []).map(
                  (ch) => (
                    <div
                      key={ch.channel}
                      className="flex items-start justify-between gap-2 rounded-md border p-2.5 text-xs"
                    >
                      <div>
                        <span className="font-semibold uppercase">{ch.channel}</span>
                        <p className="text-muted-foreground">{ch.reason}</p>
                      </div>
                      <Badge variant={ch.configured ? "default" : "secondary"}>
                        {ch.configured ? "Available" : "Unavailable"}
                      </Badge>
                    </div>
                  )
                )}
              </div>

              {prefs && (
                <div className="space-y-3 border-t pt-4">
                  <h4 className="text-sm font-medium">Topic Subscriptions</h4>
                  {(
                    [
                      ["claims_updates", "Claims & Surveyor Updates"],
                      ["payment_reminders", "Payment & Receipt Alerts"],
                      ["renewal_reminders", "Policy Renewal Reminders"],
                      ["document_alerts", "Document Verification Alerts"],
                      ["repair_roadside_alerts", "Repair & Roadside Updates"],
                      ["grievance_updates", "Grievance & Escalation Updates"],
                      ["marketing_updates", "Optional Product Updates"],
                    ] as const
                  ).map(([field, label]) => (
                    <div key={field} className="flex items-center gap-2">
                      <Checkbox
                        id={field}
                        checked={Boolean(prefs[field])}
                        onCheckedChange={(checked) =>
                          updatePrefMutation.mutate({ [field]: Boolean(checked) })
                        }
                      />
                      <Label htmlFor={field} className="text-sm">
                        {label}
                      </Label>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
