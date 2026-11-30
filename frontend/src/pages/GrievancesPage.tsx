import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ExternalLink, MessageSquareWarning, Send, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import type { GrievanceDetail, GrievanceListPayload } from "@/types/phase9";

const CATEGORIES = [
  ["claim_delay", "Claim Processing Delay"],
  ["claim_rejection_dispute", "Claim Rejection Dispute"],
  ["settlement_amount_dispute", "Settlement Amount Dispute"],
  ["policy_issuance_error", "Policy Issuance / Endorsement Error"],
  ["billing_refund_dispute", "Billing / Refund Dispute"],
  ["service_quality", "Service / Garage Quality"],
  ["privacy_data_concern", "Privacy / Data Concern"],
  ["other", "Other Grievance"],
] as const;

export function GrievancesPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [category, setCategory] = useState<string>("claim_delay");
  const [subject, setSubject] = useState("");
  const [description, setDescription] = useState("");
  const [replyText, setReplyText] = useState("");
  const [escalateReason, setEscalateReason] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["phase9-grievances"],
    queryFn: () => apiRequest<GrievanceListPayload>("/customer/grievances"),
  });

  const detailQuery = useQuery({
    queryKey: ["phase9-grievance-detail", selectedId],
    queryFn: () => apiRequest<GrievanceDetail>(`/customer/grievances/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<GrievanceDetail>("/customer/grievances", {
        method: "POST",
        body: JSON.stringify({
          category,
          subject,
          description,
          priority: "normal",
          idempotency_key: `grv-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        }),
      }),
    onSuccess: (created) => {
      setSubject("");
      setDescription("");
      setSelectedId(created.id);
      setNotice(`Grievance ${created.grievance_reference} registered.`);
      void queryClient.invalidateQueries({ queryKey: ["phase9-grievances"] });
    },
  });

  const replyMutation = useMutation({
    mutationFn: () =>
      apiRequest<GrievanceDetail>(`/customer/grievances/${selectedId}/messages`, {
        method: "POST",
        body: JSON.stringify({ message: replyText }),
      }),
    onSuccess: () => {
      setReplyText("");
      void queryClient.invalidateQueries({ queryKey: ["phase9-grievance-detail", selectedId] });
    },
  });

  const escalateMutation = useMutation({
    mutationFn: () =>
      apiRequest<GrievanceDetail>(`/customer/grievances/${selectedId}/escalate`, {
        method: "POST",
        body: JSON.stringify({ reason: escalateReason }),
      }),
    onSuccess: (updated) => {
      setEscalateReason("");
      setNotice(`Escalated to ${updated.grievance_officer_team ?? updated.escalation_level}.`);
      void queryClient.invalidateQueries({ queryKey: ["phase9-grievances"] });
      void queryClient.invalidateQueries({ queryKey: ["phase9-grievance-detail", selectedId] });
    },
  });

  const guidance = listQuery.data?.regulator_guidance;

  return (
    <AppShell title="Grievances & Escalations">
      <div className="space-y-6">
        {notice && (
          <Alert>
            <ShieldAlert className="h-4 w-4" />
            <AlertTitle>Grievance Updated</AlertTitle>
            <AlertDescription>{notice}</AlertDescription>
          </Alert>
        )}

        <div className="grid gap-6 lg:grid-cols-3">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <MessageSquareWarning className="h-5 w-5" />
                Register a Grievance
              </CardTitle>
              <CardDescription>
                Formal escalation for unresolved claims, policy errors, billing disputes, or service issues.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="grievance-category">Category</Label>
                <select
                  id="grievance-category"
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  {CATEGORIES.map(([val, label]) => (
                    <option key={val} value={val}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="grievance-subject">Subject</Label>
                <Input
                  id="grievance-subject"
                  placeholder="Brief summary of the issue"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="grievance-description">Detailed Description</Label>
                <textarea
                  id="grievance-description"
                  rows={4}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm"
                  placeholder="Include dates, policy/claim references, and expected resolution..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </div>
              <Button
                className="w-full"
                disabled={createMutation.isPending || subject.trim().length < 5 || description.trim().length < 15}
                onClick={() => createMutation.mutate()}
              >
                Submit Grievance
              </Button>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Your Grievances ({listQuery.data?.total_count ?? 0})</CardTitle>
              <CardDescription>
                {guidance?.platform_sla_note ??
                  "Track formal grievance status, SLA timelines, and escalation tiers."}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {(listQuery.data?.items.length ?? 0) === 0 && (
                <p className="text-sm text-muted-foreground">No grievances filed yet.</p>
              )}
              <div className="space-y-2">
                {listQuery.data?.items.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => setSelectedId(g.id)}
                    className={`w-full rounded-lg border p-3 text-left transition-colors hover:bg-muted/40 ${
                      selectedId === g.id ? "border-primary bg-primary/5" : ""
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs text-muted-foreground">
                          {g.grievance_reference}
                        </span>
                        <h4 className="font-medium">{g.subject}</h4>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge variant="outline">{g.escalation_level}</Badge>
                        <Badge>{g.status}</Badge>
                      </div>
                    </div>
                  </button>
                ))}
              </div>

              {detailQuery.data && (
                <div className="space-y-4 rounded-lg border bg-muted/20 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h4 className="font-semibold">
                        {detailQuery.data.grievance_reference} — {detailQuery.data.subject}
                      </h4>
                      <p className="text-xs text-muted-foreground">
                        Team: {detailQuery.data.grievance_officer_team ?? "Grievance Desk"} | External Insurer:{" "}
                        {detailQuery.data.external_insurer_status}
                      </p>
                    </div>
                    <Badge>{detailQuery.data.status}</Badge>
                  </div>

                  <p className="text-xs text-muted-foreground">
                    {detailQuery.data.external_insurer_status_note}
                  </p>

                  <div className="space-y-2">
                    <h5 className="text-xs font-semibold uppercase text-muted-foreground">
                      Customer-Visible Messages
                    </h5>
                    {detailQuery.data.messages.map((m) => (
                      <div key={m.id} className="rounded border bg-background p-2.5 text-sm">
                        <span className="text-xs font-semibold uppercase text-muted-foreground">
                          {m.sender_type}:{" "}
                        </span>
                        {m.message}
                      </div>
                    ))}
                    <div className="flex gap-2">
                      <Input
                        placeholder="Add follow-up message..."
                        value={replyText}
                        onChange={(e) => setReplyText(e.target.value)}
                      />
                      <Button
                        size="sm"
                        disabled={!replyText.trim() || replyMutation.isPending}
                        onClick={() => replyMutation.mutate()}
                      >
                        <Send className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>

                  {detailQuery.data.status !== "closed" &&
                    detailQuery.data.escalation_level !== "level_3_principal_officer" && (
                      <div className="space-y-2 border-t pt-3">
                        <Label htmlFor="escalate-reason" className="text-xs font-semibold">
                          Escalate to Next Grievance Officer Tier
                        </Label>
                        <div className="flex gap-2">
                          <Input
                            id="escalate-reason"
                            placeholder="Reason for escalation (min 10 characters)..."
                            value={escalateReason}
                            onChange={(e) => setEscalateReason(e.target.value)}
                          />
                          <Button
                            variant="destructive"
                            size="sm"
                            disabled={escalateReason.trim().length < 10 || escalateMutation.isPending}
                            onClick={() => escalateMutation.mutate()}
                          >
                            <AlertTriangle className="mr-1 h-4 w-4" />
                            Escalate
                          </Button>
                        </div>
                      </div>
                    )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {guidance && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Regulatory & Ombudsman Escalation Resources</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 md:grid-cols-2 text-sm">
              <div className="rounded-md border p-3 space-y-1">
                <div className="font-medium flex items-center gap-1.5">
                  IRDAI Bima Bharosa Portal <ExternalLink className="h-3.5 w-3.5" />
                </div>
                <p className="text-xs text-muted-foreground">{guidance.bima_bharosa_note}</p>
                <p className="font-mono text-xs">{guidance.bima_bharosa_portal}</p>
              </div>
              <div className="rounded-md border p-3 space-y-1">
                <div className="font-medium flex items-center gap-1.5">
                  Council for Insurance Ombudsmen <ExternalLink className="h-3.5 w-3.5" />
                </div>
                <p className="text-xs text-muted-foreground">{guidance.ombudsman_note}</p>
                <p className="font-mono text-xs">{guidance.ombudsman_portal}</p>
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
