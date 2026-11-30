import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download, FileLock2, ShieldCheck, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import type { PrivacyOverviewPayload, PrivacyRequestItem } from "@/types/phase9";

export function PrivacyPage() {
  const queryClient = useQueryClient();
  const [deleteReason, setDeleteReason] = useState("");
  const [confirmPhrase, setConfirmPhrase] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);

  const overviewQuery = useQuery({
    queryKey: ["phase9-privacy-overview"],
    queryFn: () => apiRequest<PrivacyOverviewPayload>("/customer/privacy/overview"),
  });

  const exportMutation = useMutation({
    mutationFn: () =>
      apiRequest<PrivacyRequestItem>("/customer/privacy/requests", {
        method: "POST",
        body: JSON.stringify({ request_type: "data_export", reason: "Customer requested personal data export" }),
      }),
    onSuccess: (res) => {
      setFeedback(`Data export request ${res.request_reference} completed.`);
      void queryClient.invalidateQueries({ queryKey: ["phase9-privacy-overview"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () =>
      apiRequest<PrivacyRequestItem>("/customer/privacy/deletion-request", {
        method: "POST",
        body: JSON.stringify({ reason: deleteReason, confirm_phrase: confirmPhrase }),
      }),
    onSuccess: (res) => {
      setDeleteReason("");
      setConfirmPhrase("");
      setFeedback(
        `Account deletion request ${res.request_reference} status: ${res.status}. ${res.hold_summary ?? ""}`
      );
      void queryClient.invalidateQueries({ queryKey: ["phase9-privacy-overview"] });
    },
  });

  const cancelDeletionMutation = useMutation({
    mutationFn: (requestId: string) =>
      apiRequest<PrivacyRequestItem>(`/customer/privacy/deletion-request/${requestId}/cancel`, {
        method: "POST",
      }),
    onSuccess: (res) => {
      setFeedback(`Deletion request ${res.request_reference} cancelled.`);
      void queryClient.invalidateQueries({ queryKey: ["phase9-privacy-overview"] });
    },
  });

  const data = overviewQuery.data;

  return (
    <AppShell title="Privacy, Consents & Account Deletion">
      <div className="space-y-6">
        {feedback && (
          <Alert>
            <ShieldCheck className="h-4 w-4" />
            <AlertTitle>Privacy Update</AlertTitle>
            <AlertDescription>{feedback}</AlertDescription>
          </Alert>
        )}

        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <FileLock2 className="h-5 w-5" />
                Privacy Notice & Data Categories
              </CardTitle>
              <CardDescription>
                Policy v{data?.privacy_policy_version ?? "2026-11"} • Terms v
                {data?.terms_of_service_version ?? "2026-11"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {data?.data_categories_collected.map((item) => (
                <div key={item.category} className="rounded-md border p-3 text-sm space-y-1">
                  <div className="font-medium">{item.category}</div>
                  <p className="text-xs text-muted-foreground">{item.purpose}</p>
                  <p className="text-xs text-muted-foreground">Retention: {item.retention}</p>
                </div>
              ))}
              <Button
                variant="outline"
                disabled={exportMutation.isPending}
                onClick={() => exportMutation.mutate()}
              >
                <Download className="mr-2 h-4 w-4" />
                Request Personal Data Export
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-destructive">
                <Trash2 className="h-5 w-5" />
                Account Deletion & Dependency Holds
              </CardTitle>
              <CardDescription>
                Active policies, open claims, pending payments/refunds, or unresolved grievances block immediate deletion. Statutory financial/claim audit logs are never destructively erased.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {data?.active_deletion_request ? (
                <div className="rounded-lg border border-amber-500/40 bg-amber-500/5 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold">
                      {data.active_deletion_request.request_reference}
                    </span>
                    <Badge>{data.active_deletion_request.status}</Badge>
                  </div>
                  {data.active_deletion_request.hold_summary && (
                    <p className="text-sm">{data.active_deletion_request.hold_summary}</p>
                  )}
                  {data.active_deletion_request.holds.length > 0 && (
                    <ul className="space-y-1.5 text-xs">
                      {data.active_deletion_request.holds.map((h) => (
                        <li key={h.id} className="flex items-start gap-2">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                          <span>{h.reason}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={cancelDeletionMutation.isPending}
                    onClick={() => cancelDeletionMutation.mutate(data.active_deletion_request!.id)}
                  >
                    Cancel Deletion Request
                  </Button>
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="delete-reason">Reason for Account Deletion</Label>
                    <textarea
                      id="delete-reason"
                      rows={3}
                      className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                      placeholder="Explain why you want to delete your account..."
                      value={deleteReason}
                      onChange={(e) => setDeleteReason(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="confirm-phrase">
                      Type <span className="font-mono font-semibold">DELETE MY ACCOUNT</span> to confirm
                    </Label>
                    <Input
                      id="confirm-phrase"
                      placeholder="DELETE MY ACCOUNT"
                      value={confirmPhrase}
                      onChange={(e) => setConfirmPhrase(e.target.value)}
                    />
                  </div>
                  <Button
                    variant="destructive"
                    disabled={
                      deleteReason.trim().length < 5 ||
                      confirmPhrase.trim() !== "DELETE MY ACCOUNT" ||
                      deleteMutation.isPending
                    }
                    onClick={() => deleteMutation.mutate()}
                  >
                    Submit Account Deletion Request
                  </Button>
                </div>
              )}

              {(data?.recent_privacy_requests.length ?? 0) > 0 && (
                <div className="border-t pt-3 space-y-2">
                  <h4 className="text-xs font-semibold uppercase text-muted-foreground">
                    Recent Privacy Requests
                  </h4>
                  {data?.recent_privacy_requests.map((r) => (
                    <div key={r.id} className="flex items-center justify-between text-xs border rounded p-2">
                      <span>
                        {r.request_reference} ({r.request_type})
                      </span>
                      <Badge variant="outline">{r.status}</Badge>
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
