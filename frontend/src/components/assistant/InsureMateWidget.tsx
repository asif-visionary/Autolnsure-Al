import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  History,
  LifeBuoy,
  Minimize2,
  Plus,
  Send,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiRequest } from "@/lib/api";
import type {
  AssistantCapabilities,
  AssistantConversation,
  AssistantConversationDetail,
  HandoffConfirmResponse,
  HandoffPreview,
  SendMessageResponse,
  SuggestedPromptItem,
  SupportedLanguage,
} from "@/types/assistant";

export function InsureMateWidget() {
  const queryClient = useQueryClient();
  const [isOpen, setIsOpen] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [language, setLanguage] = useState<SupportedLanguage>("en");
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [handoffPreview, setHandoffPreview] = useState<HandoffPreview | null>(null);
  const [handoffResult, setHandoffResult] = useState<HandoffConfirmResponse | null>(null);
  const [feedbackSubmitted, setFeedbackSubmitted] = useState<Record<string, string>>({});

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && isOpen) {
        setIsOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen]);

  const capsQuery = useQuery({
    queryKey: ["assistant-capabilities"],
    queryFn: () => apiRequest<AssistantCapabilities>("/customer/assistant/capabilities"),
    enabled: isOpen,
  });

  const suggestionsQuery = useQuery({
    queryKey: ["assistant-suggestions", language],
    queryFn: () =>
      apiRequest<SuggestedPromptItem[]>(`/customer/assistant/suggestions?language=${language}`),
    enabled: isOpen,
  });

  const conversationsQuery = useQuery({
    queryKey: ["assistant-conversations"],
    queryFn: () => apiRequest<AssistantConversation[]>("/customer/assistant/conversations"),
    enabled: isOpen,
  });

  const convId = activeConvId ?? conversationsQuery.data?.[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["assistant-conversation", convId],
    queryFn: () =>
      apiRequest<AssistantConversationDetail>(`/customer/assistant/conversations/${convId}`),
    enabled: isOpen && Boolean(convId),
  });

  const createConvMutation = useMutation({
    mutationFn: () =>
      apiRequest<AssistantConversation>("/customer/assistant/conversations", {
        method: "POST",
        body: JSON.stringify({ language }),
      }),
    onSuccess: (created) => {
      setActiveConvId(created.id);
      setShowHistory(false);
      setHandoffPreview(null);
      setHandoffResult(null);
      void queryClient.invalidateQueries({ queryKey: ["assistant-conversations"] });
    },
  });

  const deleteConvMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/customer/assistant/conversations/${id}`, { method: "DELETE" }),
    onSuccess: (_res, id) => {
      if (activeConvId === id) setActiveConvId(null);
      void queryClient.invalidateQueries({ queryKey: ["assistant-conversations"] });
    },
  });

  const sendMessageMutation = useMutation({
    mutationFn: async (content: string) => {
      let targetId = convId;
      if (!targetId) {
        const created = await apiRequest<AssistantConversation>(
          "/customer/assistant/conversations",
          {
            method: "POST",
            body: JSON.stringify({ language }),
          }
        );
        targetId = created.id;
        setActiveConvId(created.id);
        void queryClient.invalidateQueries({ queryKey: ["assistant-conversations"] });
      }
      return apiRequest<SendMessageResponse>(
        `/customer/assistant/conversations/${targetId}/messages`,
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({ content, language }),
        }
      );
    },
    onSuccess: (res) => {
      setDraft("");
      void queryClient.invalidateQueries({
        queryKey: ["assistant-conversation", res.assistant_message.conversation_id],
      });
      void queryClient.invalidateQueries({ queryKey: ["assistant-conversations"] });
    },
  });

  const feedbackMutation = useMutation({
    mutationFn: (payload: { messageId: string; rating: "helpful" | "not_helpful" }) =>
      apiRequest(`/customer/assistant/messages/${payload.messageId}/feedback`, {
        method: "POST",
        body: JSON.stringify({ rating: payload.rating }),
      }),
    onSuccess: (_res, vars) => {
      setFeedbackSubmitted((prev) => ({ ...prev, [vars.messageId]: vars.rating }));
    },
  });

  const previewHandoffMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<HandoffPreview>(`/customer/assistant/conversations/${id}/handoff/preview`, {
        method: "POST",
      }),
    onSuccess: (preview) => setHandoffPreview(preview),
  });

  const confirmHandoffMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<HandoffConfirmResponse>(
        `/customer/assistant/conversations/${id}/handoff/confirm`,
        {
          method: "POST",
          headers: { "Idempotency-Key": crypto.randomUUID() },
          body: JSON.stringify({ consent_confirmed: true }),
        }
      ),
    onSuccess: (res) => {
      setHandoffPreview(null);
      setHandoffResult(res);
    },
  });

  if (!isOpen) {
    return (
      <div className="fixed bottom-4 right-4 z-40">
        <Button
          type="button"
          size="lg"
          className="rounded-full shadow-lg"
          aria-label="Open InsureMate AI Assistant"
          onClick={() => setIsOpen(true)}
        >
          <Bot className="mr-2 h-4 w-4" />
          InsureMate AI
        </Button>
      </div>
    );
  }

  const messages = detailQuery.data?.messages ?? [];

  return (
    <section
      aria-label="InsureMate AI Assistant"
      className="fixed bottom-4 right-4 z-40 flex h-[540px] w-[min(94vw,400px)] flex-col overflow-hidden rounded-xl border bg-card shadow-2xl"
    >
      <header className="flex items-center justify-between border-b bg-primary/5 px-3 py-2.5">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-primary" />
          <div>
            <p className="text-xs font-semibold">InsureMate AI</p>
            <p className="text-[10px] text-muted-foreground">
              Guidance only · Verified account context
            </p>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <select
            aria-label="Assistant language"
            className="h-7 rounded border bg-background px-1.5 text-[11px]"
            value={language}
            onChange={(e) => setLanguage(e.target.value as SupportedLanguage)}
          >
            <option value="en">EN</option>
            <option value="ta">தமிழ்</option>
          </select>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            aria-label="Conversation history"
            onClick={() => setShowHistory((v) => !v)}
          >
            <History className="h-3.5 w-3.5" />
          </Button>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            aria-label="New chat"
            onClick={() => createConvMutation.mutate()}
          >
            <Plus className="h-3.5 w-3.5" />
          </Button>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            aria-label="Minimize InsureMate"
            onClick={() => setIsOpen(false)}
          >
            <Minimize2 className="h-3.5 w-3.5" />
          </Button>
          <Button
            type="button"
            size="icon"
            variant="ghost"
            className="h-7 w-7"
            aria-label="Close InsureMate"
            onClick={() => setIsOpen(false)}
          >
            <X className="h-3.5 w-3.5" />
          </Button>
        </div>
      </header>

      {capsQuery.data && !capsQuery.data.provider_healthy ? (
        <Alert className="m-2 py-2">
          <AlertDescription className="text-[11px]">
            Local AI model is currently unavailable (
            {capsQuery.data.unavailable_reason || "Ollama offline"}). Portal features remain fully
            available.
          </AlertDescription>
        </Alert>
      ) : null}

      {showHistory ? (
        <div className="flex-1 space-y-2 overflow-y-auto p-3 text-xs">
          <p className="font-semibold">Your Conversations</p>
          {(conversationsQuery.data ?? []).map((c) => (
            <div
              key={c.id}
              className="flex items-center justify-between rounded border p-2 hover:bg-muted/40"
            >
              <button
                type="button"
                className="flex-1 truncate text-left font-medium"
                onClick={() => {
                  setActiveConvId(c.id);
                  setShowHistory(false);
                }}
              >
                {c.title}
              </button>
              <Button
                type="button"
                size="icon"
                variant="ghost"
                className="h-6 w-6"
                aria-label={`Delete conversation ${c.title}`}
                onClick={() => deleteConvMutation.mutate(c.id)}
              >
                <Trash2 className="h-3 w-3" />
              </Button>
            </div>
          ))}
        </div>
      ) : (
        <div className="flex-1 space-y-3 overflow-y-auto p-3" aria-live="polite">
          {messages.length === 0 ? (
            <div className="space-y-2 text-xs">
              <p className="rounded-lg bg-muted/40 p-2.5 text-muted-foreground">
                {language === "ta"
                  ? "வணக்கம்! உங்கள் பாலிசி, claim அல்லது ஆவணங்கள் குறித்து கேளுங்கள்."
                  : "Hello! Ask me about your policies, claims, missing documents, or renewals."}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(suggestionsQuery.data ?? []).map((s) => (
                  <button
                    key={s.prompt}
                    type="button"
                    className="rounded-full border bg-background px-2.5 py-1 text-[11px] hover:border-primary"
                    onClick={() => sendMessageMutation.mutate(s.prompt)}
                  >
                    {s.prompt}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m) => (
              <div
                key={m.id}
                className={
                  m.sender === "user"
                    ? "ml-8 rounded-lg bg-primary px-3 py-2 text-xs text-primary-foreground"
                    : "mr-4 space-y-1.5 rounded-lg border bg-muted/30 px-3 py-2 text-xs"
                }
              >
                <p className="whitespace-pre-wrap">{m.content}</p>
                {m.sources.length > 0 ? (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {m.sources.map((src) => (
                      <Badge key={src.source_id} variant="outline" className="text-[10px]">
                        {src.route_url ? (
                          <Link to={src.route_url} className="hover:underline">
                            {src.title}
                          </Link>
                        ) : (
                          src.title
                        )}
                      </Badge>
                    ))}
                  </div>
                ) : null}
                <div className="flex items-center justify-between text-[10px] opacity-75">
                  <span>{new Date(m.created_at).toLocaleTimeString("en-IN")}</span>
                  {m.sender === "assistant" ? (
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        aria-label="Helpful"
                        className={feedbackSubmitted[m.id] === "helpful" ? "text-emerald-600" : ""}
                        onClick={() =>
                          feedbackMutation.mutate({ messageId: m.id, rating: "helpful" })
                        }
                      >
                        <ThumbsUp className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        aria-label="Not helpful"
                        className={
                          feedbackSubmitted[m.id] === "not_helpful" ? "text-destructive" : ""
                        }
                        onClick={() =>
                          feedbackMutation.mutate({ messageId: m.id, rating: "not_helpful" })
                        }
                      >
                        <ThumbsDown className="h-3 w-3" />
                      </button>
                    </div>
                  ) : null}
                </div>
              </div>
            ))
          )}

          {sendMessageMutation.isPending ? (
            <p className="text-[11px] text-muted-foreground">InsureMate is thinking...</p>
          ) : null}

          {handoffPreview ? (
            <div className="space-y-2 rounded-lg border border-primary/40 bg-primary/5 p-2.5 text-xs">
              <p className="font-semibold">Confirm Human Support Handover</p>
              <p className="text-[11px] text-muted-foreground">{handoffPreview.notice}</p>
              <p className="whitespace-pre-wrap rounded bg-background p-2 text-[11px]">
                {handoffPreview.proposed_summary}
              </p>
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  disabled={confirmHandoffMutation.isPending}
                  onClick={() => confirmHandoffMutation.mutate(handoffPreview.conversation_id)}
                >
                  Confirm & Create Ticket
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setHandoffPreview(null)}
                >
                  Cancel
                </Button>
              </div>
            </div>
          ) : null}

          {handoffResult ? (
            <Alert>
              <AlertDescription className="text-xs">
                Support ticket <strong>{handoffResult.ticket_reference}</strong> created.{" "}
                <Link to="/support" className="underline">
                  View in Support
                </Link>
              </AlertDescription>
            </Alert>
          ) : null}
        </div>
      )}

      <footer className="space-y-1.5 border-t p-2.5">
        <form
          className="flex gap-1.5"
          onSubmit={(e) => {
            e.preventDefault();
            if (!draft.trim()) return;
            sendMessageMutation.mutate(draft.trim());
          }}
        >
          <Input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={
              language === "ta" ? "உங்கள் கேள்வியை தட்டச்சு செய்க..." : "Ask InsureMate..."
            }
            aria-label="Message InsureMate"
            className="h-8 text-xs"
          />
          <Button
            type="submit"
            size="sm"
            className="h-8 px-2.5"
            aria-label="Send message"
            disabled={sendMessageMutation.isPending || !draft.trim()}
          >
            <Send className="h-3.5 w-3.5" />
          </Button>
        </form>
        <div className="flex items-center justify-between text-[10px] text-muted-foreground">
          <span>AI guidance only — not an official insurer decision.</span>
          {convId ? (
            <button
              type="button"
              className="inline-flex items-center gap-1 text-primary hover:underline"
              onClick={() => previewHandoffMutation.mutate(convId)}
            >
              <LifeBuoy className="h-3 w-3" /> Talk to Human
            </button>
          ) : null}
        </div>
      </footer>
    </section>
  );
}
