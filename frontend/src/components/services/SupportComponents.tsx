import { useState } from "react";
import { MessageSquare, Paperclip } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type {
  SupportAttachmentItem,
  SupportMessageItem,
  SupportTicketSummary,
} from "@/types/services";

export function SupportTicketCard({
  ticket,
  selected,
  onSelect,
}: {
  ticket: SupportTicketSummary;
  selected?: boolean;
  onSelect: () => void;
}) {
  return (
    <Card
      className={
        selected ? "border-primary bg-primary/5" : "cursor-pointer hover:border-primary/50"
      }
      onClick={onSelect}
    >
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-sm">
            <MessageSquare className="h-4 w-4 text-primary" />
            {ticket.ticket_reference}
          </CardTitle>
          <Badge variant="outline" className="capitalize">
            {ticket.status.replaceAll("_", " ")}
          </Badge>
        </div>
        <CardDescription className="text-xs font-medium text-foreground">
          {ticket.subject}
        </CardDescription>
      </CardHeader>
      <CardContent className="text-[11px] text-muted-foreground">
        Category: {ticket.category.replaceAll("_", " ")} · Priority: {ticket.priority}
      </CardContent>
    </Card>
  );
}

export function SupportTicketConversation({
  messages,
  disabled,
  onSendReply,
  isSending,
}: {
  messages: SupportMessageItem[];
  disabled: boolean;
  onSendReply: (msg: string) => void;
  isSending: boolean;
}) {
  const [reply, setReply] = useState("");
  return (
    <div className="space-y-3">
      <div className="max-h-72 space-y-2 overflow-y-auto rounded border bg-muted/20 p-3">
        {messages.map((m) => (
          <div
            key={m.id}
            className={
              m.sender_type === "customer"
                ? "ml-6 rounded-lg bg-primary/10 p-2.5 text-xs"
                : "mr-6 rounded-lg border bg-card p-2.5 text-xs"
            }
          >
            <div className="mb-1 flex items-center justify-between text-[11px] text-muted-foreground">
              <span className="font-semibold capitalize">{m.sender_type}</span>
              <span>{new Date(m.created_at).toLocaleString("en-IN")}</span>
            </div>
            <p className="whitespace-pre-wrap text-foreground">{m.message}</p>
          </div>
        ))}
      </div>
      {!disabled ? (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!reply.trim()) return;
            onSendReply(reply.trim());
            setReply("");
          }}
        >
          <Input
            placeholder="Write a reply..."
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            aria-label="Ticket reply"
          />
          <Button type="submit" size="sm" disabled={isSending || !reply.trim()}>
            Send
          </Button>
        </form>
      ) : (
        <p className="text-xs text-muted-foreground">
          This ticket is closed. Request reopen if you need further assistance.
        </p>
      )}
    </div>
  );
}

export function SupportAttachmentUploader({
  attachments,
  documents,
  disabled,
  onAttach,
}: {
  attachments: SupportAttachmentItem[];
  documents: Array<{ id: string; original_filename: string }>;
  disabled: boolean;
  onAttach: (documentId: string) => void;
}) {
  const [selectedDocId, setSelectedDocId] = useState(documents[0]?.id ?? "");
  return (
    <div className="space-y-2 rounded border p-3 text-xs">
      <p className="flex items-center gap-1.5 font-medium">
        <Paperclip className="h-3.5 w-3.5" />
        Attachments ({attachments.length})
      </p>
      {attachments.length > 0 ? (
        <ul className="space-y-1 text-muted-foreground">
          {attachments.map((att) => (
            <li key={att.id}>Document ID: {att.document_id}</li>
          ))}
        </ul>
      ) : null}
      {!disabled && documents.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          <select
            className="h-8 rounded border bg-background px-2 text-xs"
            value={selectedDocId}
            onChange={(e) => setSelectedDocId(e.target.value)}
            aria-label="Select verified document"
          >
            {documents.map((d) => (
              <option key={d.id} value={d.id}>
                {d.original_filename}
              </option>
            ))}
          </select>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={!selectedDocId}
            onClick={() => onAttach(selectedDocId)}
          >
            Attach Document
          </Button>
        </div>
      ) : null}
    </div>
  );
}
