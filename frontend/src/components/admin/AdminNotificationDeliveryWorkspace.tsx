import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bell, CheckCircle2, Mail, RefreshCw, RotateCcw } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiClientError, apiRequest } from "@/lib/api";

interface ChannelProviderStatusItem {
  channel: string;
  configured: boolean;
  status: string;
  provider_mode: string;
}

interface AdminOutboxDeliveryItem {
  id: string;
  customer_id: string;
  channel: string;
  event_type: string;
  category: string;
  is_critical: boolean;
  title: string;
  status: string;
  provider_name: string | null;
  failure_reason: string | null;
  created_at: string;
}

interface AdminDeliveryOverviewResponse {
  generated_at: string;
  total_outbox: number;
  queued_count: number;
  sent_count: number;
  delivered_count: number;
  failed_count: number;
  unavailable_count: number;
  suppressed_count: number;
  channels: ChannelProviderStatusItem[];
  recent_items: AdminOutboxDeliveryItem[];
}

interface NotificationTemplateItem {
  id: string;
  template_code: string;
  event_type: string;
  channel: string;
  language: string;
  subject: string;
  body: string;
  version: number;
  is_active: boolean;
}

export function AdminNotificationDeliveryWorkspace() {
  const queryClient = useQueryClient();
  const [tplCode, setTplCode] = useState("CLAIM_SUBMITTED_EN");
  const [tplEvent, setTplEvent] = useState("CLAIM_SUBMITTED");
  const [tplSubject, setTplSubject] = useState("Claim {{claim_reference}} submitted");
  const [tplBody, setTplBody] = useState("Your claim {{claim_reference}} has been received.");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const overviewQuery = useQuery<AdminDeliveryOverviewResponse>({
    queryKey: ["admin-notif-delivery-overview"],
    queryFn: () => apiRequest<AdminDeliveryOverviewResponse>("/admin/notifications/delivery-status"),
  });

  const failedQuery = useQuery<AdminOutboxDeliveryItem[]>({
    queryKey: ["admin-notif-failed"],
    queryFn: () => apiRequest<AdminOutboxDeliveryItem[]>("/admin/notifications/failed"),
  });

  const templatesQuery = useQuery<NotificationTemplateItem[]>({
    queryKey: ["admin-notif-templates"],
    queryFn: () => apiRequest<NotificationTemplateItem[]>("/admin/notification-templates"),
  });

  const retryMutation = useMutation({
    mutationFn: (outboxId: string) =>
      apiRequest<AdminOutboxDeliveryItem>(`/admin/notifications/${outboxId}/retry`, {
        method: "POST",
      }),
    onSuccess: (res) => {
      setErr(null);
      setMsg(`Retried delivery ${res.id.slice(0, 8)} — status: ${res.status}.`);
      void queryClient.invalidateQueries({ queryKey: ["admin-notif-delivery-overview"] });
      void queryClient.invalidateQueries({ queryKey: ["admin-notif-failed"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Retry failed."),
  });

  const createTplMutation = useMutation({
    mutationFn: () =>
      apiRequest<NotificationTemplateItem>("/admin/notification-templates", {
        method: "POST",
        body: JSON.stringify({
          template_code: tplCode.trim(),
          event_type: tplEvent.trim(),
          channel: "in_app",
          language: "en",
          subject: tplSubject.trim(),
          body: tplBody.trim(),
          supported_variables: ["claim_reference"],
        }),
      }),
    onSuccess: (t) => {
      setErr(null);
      setMsg(`Created template ${t.template_code} (v${t.version}).`);
      void queryClient.invalidateQueries({ queryKey: ["admin-notif-templates"] });
    },
    onError: (e) => setErr(e instanceof ApiClientError ? e.message : "Failed to create template."),
  });

  const ov = overviewQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-semibold">System Notification Delivery &amp; Templates</h2>
          <p className="text-sm text-muted-foreground">
            Monitor outbox deliveries, provider channel status, failed retries, and versioned templates.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void overviewQuery.refetch()}>
          <RefreshCw className="mr-1.5 h-4 w-4" />
          Refresh
        </Button>
      </div>

      {msg && (
        <Alert>
          <CheckCircle2 className="h-4 w-4" />
          <AlertTitle>Notification Update</AlertTitle>
          <AlertDescription>{msg}</AlertDescription>
        </Alert>
      )}
      {err && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{err}</AlertDescription>
        </Alert>
      )}

      <div className="grid gap-4 sm:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Total Outbox</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold">{ov?.total_outbox ?? "..."}</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Delivered / Sent</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-emerald-600">
              {ov ? ov.delivered_count + ov.sent_count : "..."}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Failed / Unavailable</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold text-rose-600">
              {ov ? ov.failed_count + ov.unavailable_count : "..."}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-xs text-muted-foreground">Suppressed (Opt-Out)</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-2xl font-bold">{ov?.suppressed_count ?? "..."}</p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Mail className="h-4 w-4" />
            Configured Notification Channels
          </CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-4">
          {(ov?.channels ?? []).map((ch) => (
            <div key={ch.channel} className="rounded border p-3 text-xs">
              <div className="flex items-center justify-between">
                <strong className="uppercase">{ch.channel}</strong>
                <Badge variant={ch.configured ? "secondary" : "outline"}>{ch.status}</Badge>
              </div>
              <p className="mt-1 text-muted-foreground">Mode: {ch.provider_mode}</p>
            </div>
          ))}
        </CardContent>
      </Card>

      <Tabs defaultValue="failed" className="space-y-4">
        <TabsList>
          <TabsTrigger value="failed">Failed &amp; Dead-Letter Queue</TabsTrigger>
          <TabsTrigger value="templates">Notification Templates</TabsTrigger>
        </TabsList>

        <TabsContent value="failed">
          <Card>
            <CardHeader>
              <CardTitle>Failed / Unavailable Deliveries</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              {(failedQuery.data ?? []).length === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No failed notification deliveries.
                </p>
              ) : (
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs uppercase text-muted-foreground">
                      <th className="py-2 pr-4">Channel</th>
                      <th className="py-2 pr-4">Event</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2 pr-4">Reason</th>
                      <th className="py-2">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(failedQuery.data ?? []).map((item) => (
                      <tr key={item.id} className="border-b last:border-0">
                        <td className="py-2 pr-4 uppercase">{item.channel}</td>
                        <td className="py-2 pr-4 font-mono text-xs">{item.event_type}</td>
                        <td className="py-2 pr-4">
                          <Badge variant="destructive">{item.status}</Badge>
                        </td>
                        <td className="py-2 pr-4 text-xs text-muted-foreground">
                          {item.failure_reason ?? "-"}
                        </td>
                        <td className="py-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => retryMutation.mutate(item.id)}
                          >
                            <RotateCcw className="mr-1 h-3.5 w-3.5" />
                            Retry
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="templates" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Bell className="h-4 w-4" />
                Create Notification Template
              </CardTitle>
              <CardDescription>
                Variables use safe escaped <code>{"{{variable_name}}"}</code> placeholders.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 md:grid-cols-2">
              <Input value={tplCode} onChange={(e) => setTplCode(e.target.value)} placeholder="Template Code" />
              <Input value={tplEvent} onChange={(e) => setTplEvent(e.target.value)} placeholder="Event Type" />
              <Input value={tplSubject} onChange={(e) => setTplSubject(e.target.value)} placeholder="Subject" />
              <div className="flex gap-2">
                <Input value={tplBody} onChange={(e) => setTplBody(e.target.value)} placeholder="Body" />
                <Button onClick={() => createTplMutation.mutate()}>Save</Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Versioned Templates</CardTitle>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-muted-foreground">
                    <th className="py-2 pr-4">Code</th>
                    <th className="py-2 pr-4">Event / Channel</th>
                    <th className="py-2 pr-4">Subject</th>
                    <th className="py-2">Version</th>
                  </tr>
                </thead>
                <tbody>
                  {(templatesQuery.data ?? []).map((t) => (
                    <tr key={t.id} className="border-b last:border-0">
                      <td className="py-2 pr-4 font-mono text-xs">{t.template_code}</td>
                      <td className="py-2 pr-4">
                        {t.event_type} ({t.channel} / {t.language})
                      </td>
                      <td className="py-2 pr-4">{t.subject}</td>
                      <td className="py-2">v{t.version}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
