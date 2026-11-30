import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { InsureMateWidget } from "@/components/assistant/InsureMateWidget";

const mockApiRequest = vi.fn();
vi.mock("@/lib/api", () => ({
  apiRequest: (...args: unknown[]) => mockApiRequest(...args),
}));

function renderWidget() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <InsureMateWidget />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Phase 8 InsureMate AI Floating Widget", () => {
  it("opens, displays grounded answer with source link, and supports human handover", async () => {
    let sent = false;
    mockApiRequest.mockImplementation(async (path: string, opts?: RequestInit) => {
      if (path === "/customer/assistant/capabilities") {
        return {
          enabled: true,
          provider: "ollama",
          model_name: "gemma3:4b",
          model_available: true,
          provider_healthy: true,
          streaming_enabled: true,
          feedback_enabled: true,
          supported_languages: ["en", "ta"],
          disclaimer: "Guidance only",
          unavailable_reason: null,
        };
      }
      if (path.startsWith("/customer/assistant/suggestions")) {
        return [{ label: "Active Policy", prompt: "Explain my active policy.", language: "en" }];
      }
      if (path === "/customer/assistant/conversations" && !opts?.method) {
        return [{ id: "conv-1", title: "Policy Chat", language: "en", status: "active", created_at: "2026-11-30T10:00:00Z", updated_at: "2026-11-30T10:00:00Z", last_message_at: "2026-11-30T10:00:00Z" }];
      }
      if (path === "/customer/assistant/conversations/conv-1" && !opts?.method) {
        return {
          id: "conv-1",
          title: "Policy Chat",
          language: "en",
          status: "active",
          created_at: "2026-11-30T10:00:00Z",
          updated_at: "2026-11-30T10:00:00Z",
          last_message_at: "2026-11-30T10:00:00Z",
          messages: sent
            ? [
                {
                  id: "m-1",
                  conversation_id: "conv-1",
                  sender: "user",
                  content: "Explain my active policy.",
                  message_type: "chat",
                  language: "en",
                  requires_clarification: false,
                  requires_human_support: false,
                  processing_status: "completed",
                  sources: [],
                  suggested_actions: [],
                  created_at: "2026-11-30T10:01:00Z",
                },
                {
                  id: "m-2",
                  conversation_id: "conv-1",
                  sender: "assistant",
                  content: "Your ICICI Lombard policy is active.",
                  message_type: "chat",
                  language: "en",
                  requires_clarification: false,
                  requires_human_support: false,
                  processing_status: "completed",
                  sources: [
                    {
                      source_id: "pol_1",
                      source_type: "policy_record",
                      source_reference: "***8888",
                      title: "ICICI Lombard (comprehensive)",
                      document_version: null,
                      section: null,
                      page_number: null,
                      route_url: "/policies/p1",
                    },
                  ],
                  suggested_actions: [],
                  created_at: "2026-11-30T10:01:02Z",
                },
              ]
            : [],
        };
      }
      if (path === "/customer/assistant/conversations/conv-1/messages" && opts?.method === "POST") {
        sent = true;
        return {
          user_message: { id: "m-1", conversation_id: "conv-1" },
          assistant_message: { id: "m-2", conversation_id: "conv-1" },
          disclaimer: "Guidance only",
        };
      }
      if (path === "/customer/assistant/conversations/conv-1/handoff/preview") {
        return {
          conversation_id: "conv-1",
          proposed_category: "general_inquiry",
          proposed_subject: "Support handover",
          proposed_summary: "Customer asked about policy.",
          included_references: ["conv-1"],
          notice: "Only this summary will be shared.",
        };
      }
      if (path === "/customer/assistant/conversations/conv-1/handoff/confirm") {
        return {
          id: "h-1",
          conversation_id: "conv-1",
          support_ticket_id: "t-1",
          ticket_reference: "TKT-20261130-XYZ",
          ticket_status: "submitted",
          status: "submitted",
          created_at: "2026-11-30T10:02:00Z",
        };
      }
      return [];
    });

    renderWidget();
    fireEvent.click(screen.getByRole("button", { name: /Open InsureMate AI Assistant/i }));

    await waitFor(() => {
      expect(screen.getByText(/Explain my active policy\./i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText(/Explain my active policy\./i));
    await waitFor(() => {
      expect(screen.getByText(/Your ICICI Lombard policy is active\./i)).toBeInTheDocument();
      expect(screen.getByText(/ICICI Lombard \(comprehensive\)/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Talk to Human/i }));
    await waitFor(() => {
      expect(screen.getByText(/Confirm Human Support Handover/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Confirm & Create Ticket/i }));
    await waitFor(() => {
      expect(screen.getByText(/TKT-20261130-XYZ/i)).toBeInTheDocument();
    });
  });
});
