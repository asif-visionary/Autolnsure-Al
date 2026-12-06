import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, CheckCircle2, ShieldCheck, Sparkles, XCircle } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import type { StaffCopilotResponse } from "@/types/staff";

const SUGGESTED_PROMPTS: Record<string, string[]> = {
  claims: [
    "Summarise open motor claims and highlight missing documentation.",
    "Prepare a structured review summary for pending claims.",
  ],
  document: [
    "Explain OCR extraction status and highlight low-confidence documents.",
    "Prepare a verification checklist for the document queue.",
  ],
  motor: ["Summarise motor claim estimates and flag elevated risk indicators."],
  health: ["Summarise submitted health claims and hospital document requirements."],
  life: ["Prepare a nominee-document checklist for pending life claims."],
  fraud: ["Explain active fraud risk indicators and recommended investigation steps."],
};

export function StaffCopilotSection() {
  const queryClient = useQueryClient();
  const [domain, setDomain] = useState<"claims" | "document" | "motor" | "health" | "life" | "fraud">("claims");
  const [modelName, setModelName] = useState<"qwen3.5:4b" | "qwen3:4b" | "gemma3:4b">("qwen3.5:4b");
  const [compareModel, setCompareModel] = useState<string>("qwen3:4b");
  const [prompt, setPrompt] = useState("");
  const [latestRun, setLatestRun] = useState<StaffCopilotResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const historyQuery = useQuery({
    queryKey: ["staff-copilot-history"],
    queryFn: () =>
      apiRequest<
        {
          id: string;
          assistant_domain: string;
          model_name: string;
          user_prompt_redacted: string;
          response_summary: string;
          human_approval_status: string;
          created_at: string;
        }[]
      >("/staff/copilot/history"),
  });

  const chatMutation = useMutation({
    mutationFn: () =>
      apiRequest<StaffCopilotResponse>("/staff/copilot/chat", {
        method: "POST",
        body: JSON.stringify({
          assistant_domain: domain,
          prompt: prompt.trim(),
          model_name: modelName,
          compare_with_model: compareModel || null,
        }),
      }),
    onSuccess: (res) => {
      setLatestRun(res);
      setPrompt("");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-copilot-history"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Copilot request failed.");
    },
  });

  const approveMutation = useMutation({
    mutationFn: ({ runId, decision }: { runId: string; decision: "approved" | "rejected" }) =>
      apiRequest(`/staff/copilot/runs/${runId}/approve`, {
        method: "POST",
        body: JSON.stringify({ decision, note: `Human review: ${decision}` }),
      }),
    onSuccess: (_, vars) => {
      if (latestRun && latestRun.run_id === vars.runId) {
        setLatestRun({ ...latestRun, human_approval_status: vars.decision });
      }
      void queryClient.invalidateQueries({ queryKey: ["staff-copilot-history"] });
    },
  });

  return (
    <div className="space-y-6">
      <Alert>
        <ShieldCheck className="h-4 w-4" />
        <AlertTitle>InsureMate AI Staff Copilot (Advisory &amp; Permission-Validated)</AlertTitle>
        <AlertDescription>
          Powered by Qwen3.5 4B &amp; Qwen3 4B via Ollama with narrow, typed FastAPI tools. Never
          performs automatic claim approvals, rejections, or unrestricted SQL queries.
        </AlertDescription>
      </Alert>

      {errorMsg && (
        <Alert variant="destructive">
          <AlertDescription>{errorMsg}</AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Bot className="h-5 w-5 text-primary" aria-hidden="true" />
            Domain Assistant &amp; Model Evaluation
          </CardTitle>
          <CardDescription>
            Select an authorized domain assistant and optionally compare Qwen3.5 4B vs Qwen3 4B
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <Label htmlFor="copilot-domain">Assistant Domain</Label>
              <select
                id="copilot-domain"
                value={domain}
                onChange={(e) =>
                  setDomain(
                    e.target.value as "claims" | "document" | "motor" | "health" | "life" | "fraud"
                  )
                }
                className="mt-1 flex h-9 w-full rounded-md border bg-background px-3 text-sm"
              >
                <option value="claims">Claims Assistant</option>
                <option value="document">Document Assistant</option>
                <option value="motor">Motor Assistant</option>
                <option value="health">Health Assistant</option>
                <option value="life">Life Assistant</option>
                <option value="fraud">Fraud Assistant</option>
              </select>
            </div>
            <div>
              <Label htmlFor="copilot-model">Primary Model</Label>
              <select
                id="copilot-model"
                value={modelName}
                onChange={(e) =>
                  setModelName(e.target.value as "qwen3.5:4b" | "qwen3:4b" | "gemma3:4b")
                }
                className="mt-1 flex h-9 w-full rounded-md border bg-background px-3 text-sm"
              >
                <option value="qwen3.5:4b">Qwen3.5 4B</option>
                <option value="qwen3:4b">Qwen3 4B</option>
                <option value="gemma3:4b">Gemma 3 4B</option>
              </select>
            </div>
            <div>
              <Label htmlFor="copilot-compare">Comparative Evaluation</Label>
              <select
                id="copilot-compare"
                value={compareModel}
                onChange={(e) => setCompareModel(e.target.value)}
                className="mt-1 flex h-9 w-full rounded-md border bg-background px-3 text-sm"
              >
                <option value="">None</option>
                <option value="qwen3:4b">Compare with Qwen3 4B</option>
                <option value="qwen3.5:4b">Compare with Qwen3.5 4B</option>
                <option value="gemma3:4b">Compare with Gemma 3 4B</option>
              </select>
            </div>
          </div>

          {/* Suggested Prompts */}
          <div className="flex flex-wrap gap-2">
            {(SUGGESTED_PROMPTS[domain] ?? []).map((sp) => (
              <Button
                key={sp}
                type="button"
                variant="outline"
                size="sm"
                className="text-xs"
                onClick={() => setPrompt(sp)}
              >
                <Sparkles className="mr-1.5 h-3 w-3" />
                {sp}
              </Button>
            ))}
          </div>

          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (prompt.trim().length >= 2) chatMutation.mutate();
            }}
          >
            <Input
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder={`Ask ${domain} assistant...`}
              aria-label="Staff Copilot prompt"
            />
            <Button type="submit" disabled={chatMutation.isPending || prompt.trim().length < 2}>
              {chatMutation.isPending ? "Running..." : "Run Copilot"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {latestRun && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-base">
                Copilot Response ({latestRun.model_name})
              </CardTitle>
              <div className="flex items-center gap-2">
                <Badge variant="outline">{latestRun.model_provider}</Badge>
                <Badge variant="secondary">{latestRun.latency_ms} ms</Badge>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <p className="rounded-md bg-muted/50 p-3">{latestRun.response_summary}</p>

            {latestRun.comparison_summary && (
              <div className="rounded-md border p-3">
                <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">
                  Comparative Output ({latestRun.comparison_model_name})
                </p>
                <p className="text-xs">{latestRun.comparison_summary}</p>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">
                  Executed Tools
                </p>
                {latestRun.tools_executed.map((t) => (
                  <p key={t.tool_name} className="text-xs">
                    <span className="font-mono">{t.tool_name}</span>: {t.summary}
                  </p>
                ))}
              </div>
              <div>
                <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">
                  Source References
                </p>
                <div className="flex flex-wrap gap-1">
                  {latestRun.source_references.map((ref) => (
                    <Badge key={ref} variant="outline" className="font-mono text-[10px]">
                      {ref}
                    </Badge>
                  ))}
                </div>
              </div>
            </div>

            {latestRun.requires_human_approval && (
              <div className="flex items-center justify-between rounded-md border border-amber-500/40 bg-amber-500/10 p-3">
                <span className="text-xs font-medium">
                  Human Confirmation Status: <strong>{latestRun.human_approval_status}</strong>
                </span>
                {latestRun.human_approval_status === "pending" && (
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      onClick={() =>
                        approveMutation.mutate({ runId: latestRun.run_id, decision: "approved" })
                      }
                    >
                      <CheckCircle2 className="mr-1 h-3.5 w-3.5" />
                      Approve Summary
                    </Button>
                    <Button
                      size="sm"
                      variant="destructive"
                      onClick={() =>
                        approveMutation.mutate({ runId: latestRun.run_id, decision: "rejected" })
                      }
                    >
                      <XCircle className="mr-1 h-3.5 w-3.5" />
                      Reject
                    </Button>
                  </div>
                )}
              </div>
            )}

            <p className="text-xs text-muted-foreground">{latestRun.safety_notice}</p>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Recent Copilot Runs</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {(historyQuery.data ?? []).length === 0 ? (
            <p className="text-sm text-muted-foreground">No copilot runs recorded yet.</p>
          ) : (
            (historyQuery.data ?? []).map((h) => (
              <div key={h.id} className="rounded-md border p-2.5 text-xs">
                <div className="flex items-center justify-between font-medium">
                  <span>
                    {h.assistant_domain.toUpperCase()} • {h.model_name}
                  </span>
                  <Badge variant="outline">{h.human_approval_status}</Badge>
                </div>
                <p className="mt-1 text-muted-foreground">{h.user_prompt_redacted}</p>
              </div>
            ))
          )}
        </CardContent>
      </Card>
    </div>
  );
}
