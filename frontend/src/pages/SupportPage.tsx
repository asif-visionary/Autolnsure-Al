import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { ServiceEmptyState, ServiceErrorState } from "@/components/services/ServiceShared";
import {
  SupportAttachmentUploader,
  SupportTicketCard,
  SupportTicketConversation,
} from "@/components/services/SupportComponents";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { apiRequest } from "@/lib/api";
import type { SupportTicketDetail, SupportTicketSummary } from "@/types/services";

const CATEGORIES = [
  "claim_assistance",
  "policy_support",
  "vehicle_support",
  "garage_repair_issue",
  "roadside_assistance",
  "payment_issue",
  "refund_question",
  "account_login",
  "document_issue",
  "general_inquiry",
  "complaint_grievance",
];

export function SupportPage() {
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState("general_inquiry");
  const [description, setDescription] = useState("");
  const [banner, setBanner] = useState<string | null>(null);

  const ticketsQuery = useQuery({
    queryKey: ["support-tickets", categoryFilter],
    queryFn: () => {
      const qs = categoryFilter ? `?category=${encodeURIComponent(categoryFilter)}` : "";
      return apiRequest<SupportTicketSummary[]>(`/customer/support/tickets${qs}`);
    },
  });

  const activeId = selectedId ?? ticketsQuery.data?.[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["support-ticket-detail", activeId],
    queryFn: () => apiRequest<SupportTicketDetail>(`/customer/support/tickets/${activeId}`),
    enabled: Boolean(activeId),
  });

  const docsQuery = useQuery({
    queryKey: ["customer-documents-for-support"],
    queryFn: () =>
      apiRequest<Array<{ id: string; original_filename: string }>>("/customer/documents"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<SupportTicketDetail>("/customer/support/tickets", {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({ category, subject, description }),
      }),
    onSuccess: (created) => {
      setBanner(`Ticket ${created.ticket_reference} created.`);
      setSubject("");
      setDescription("");
      setSelectedId(created.id);
      void queryClient.invalidateQueries({ queryKey: ["support-tickets"] });
    },
  });

  const replyMutation = useMutation({
    mutationFn: (message: string) =>
      apiRequest(`/customer/support/tickets/${activeId}/messages`, {
        method: "POST",
        body: JSON.stringify({ message }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["support-ticket-detail", activeId] });
    },
  });

  const attachMutation = useMutation({
    mutationFn: (documentId: string) =>
      apiRequest(`/customer/support/tickets/${activeId}/attachments`, {
        method: "POST",
        body: JSON.stringify({ document_id: documentId }),
      }),
    onSuccess: () => {
      setBanner("Verified document attached to ticket.");
      void queryClient.invalidateQueries({ queryKey: ["support-ticket-detail", activeId] });
    },
  });

  const escalateMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/customer/support/tickets/${activeId}/escalate`, {
        method: "POST",
        body: JSON.stringify({ reason: "Customer requested escalation via portal" }),
      }),
    onSuccess: () => {
      setBanner("Ticket escalated for priority review.");
      void queryClient.invalidateQueries({ queryKey: ["support-ticket-detail", activeId] });
      void queryClient.invalidateQueries({ queryKey: ["support-tickets"] });
    },
  });

  const feedbackMutation = useMutation({
    mutationFn: (rating: number) =>
      apiRequest(`/customer/support/tickets/${activeId}/feedback`, {
        method: "POST",
        body: JSON.stringify({ rating }),
      }),
    onSuccess: () => {
      setBanner("Thank you for your feedback.");
      void queryClient.invalidateQueries({ queryKey: ["support-ticket-detail", activeId] });
    },
  });

  const detail = detailQuery.data;

  return (
    <AppShell title="Customer Support">
      <div className="space-y-6">
        {banner ? (
          <Alert>
            <AlertDescription>{banner}</AlertDescription>
          </Alert>
        ) : null}

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Create Support Ticket</CardTitle>
            <CardDescription className="text-xs">
              Need help with a claim, repair, payment, or policy? Open a tracked support ticket.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault();
                createMutation.mutate();
              }}
            >
              <div className="grid gap-3 md:grid-cols-2">
                <select
                  className="h-9 rounded-md border bg-background px-3 text-xs"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  aria-label="Ticket category"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
                <Input
                  placeholder="Subject (min 4 chars)..."
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  required
                  minLength={4}
                />
              </div>
              <textarea
                className="min-h-[72px] w-full rounded-md border bg-background p-2 text-xs"
                placeholder="Describe your issue (min 10 chars)..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                required
                minLength={10}
              />
              <Button type="submit" disabled={createMutation.isPending}>
                {createMutation.isPending ? "Submitting..." : "Submit Ticket"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">Your Tickets</h2>
              <select
                className="h-8 rounded border bg-background px-2 text-xs"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filter tickets by category"
              >
                <option value="">All categories</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c.replaceAll("_", " ")}
                  </option>
                ))}
              </select>
            </div>
            {ticketsQuery.isError ? (
              <ServiceErrorState message="Could not load support tickets." />
            ) : (ticketsQuery.data ?? []).length === 0 ? (
              <ServiceEmptyState
                title="No support tickets"
                description="Create a ticket above to reach our support team."
              />
            ) : (
              (ticketsQuery.data ?? []).map((t) => (
                <SupportTicketCard
                  key={t.id}
                  ticket={t}
                  selected={t.id === activeId}
                  onSelect={() => setSelectedId(t.id)}
                />
              ))
            )}
          </div>

          <div className="lg:col-span-2">
            {detail ? (
              <Card>
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="text-base">
                        {detail.ticket_reference}: {detail.subject}
                      </CardTitle>
                      <CardDescription className="text-xs">
                        Status: {detail.status.replaceAll("_", " ")} · Priority: {detail.priority}
                      </CardDescription>
                    </div>
                    <div className="flex gap-2">
                      <Badge variant="outline" className="capitalize">
                        {detail.status.replaceAll("_", " ")}
                      </Badge>
                      {!["escalated", "resolved", "closed"].includes(detail.status) ? (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={escalateMutation.isPending}
                          onClick={() => escalateMutation.mutate()}
                        >
                          Escalate
                        </Button>
                      ) : null}
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <SupportTicketConversation
                    messages={detail.messages}
                    disabled={detail.status === "closed"}
                    isSending={replyMutation.isPending}
                    onSendReply={(msg) => replyMutation.mutate(msg)}
                  />
                  <SupportAttachmentUploader
                    attachments={detail.attachments}
                    documents={docsQuery.data ?? []}
                    disabled={detail.status === "closed"}
                    onAttach={(docId) => attachMutation.mutate(docId)}
                  />
                  {["resolved", "closed"].includes(detail.status) && !detail.feedback_rating ? (
                    <div className="flex flex-wrap items-center gap-2 rounded border p-3 text-xs">
                      <span>Rate resolution:</span>
                      {[1, 2, 3, 4, 5].map((star) => (
                        <Button
                          key={star}
                          size="sm"
                          variant="outline"
                          onClick={() => feedbackMutation.mutate(star)}
                        >
                          {star} ★
                        </Button>
                      ))}
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            ) : null}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
