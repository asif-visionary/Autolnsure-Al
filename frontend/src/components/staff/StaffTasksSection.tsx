import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Plus, Send } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import type { StaffTaskDetail, StaffTaskItem } from "@/types/staff";

export function StaffTasksSection({ globalSearch }: { globalSearch: string }) {
  const queryClient = useQueryClient();
  const [insuranceFilter, setInsuranceFilter] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [priorityFilter, setPriorityFilter] = useState<string>("");
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);

  const [newTitle, setNewTitle] = useState("");
  const [newInsuranceType, setNewInsuranceType] = useState<"motor" | "health" | "life" | "general">("motor");
  const [newPriority, setNewPriority] = useState<"low" | "medium" | "high" | "urgent">("medium");
  const [newRef, setNewRef] = useState("");
  const [noteText, setNoteText] = useState("");
  const [escalateReason, setEscalateReason] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const tasksQuery = useQuery({
    queryKey: ["staff-tasks", insuranceFilter, statusFilter, priorityFilter, globalSearch],
    queryFn: () => {
      const params = new URLSearchParams();
      if (insuranceFilter) params.set("insurance_type", insuranceFilter);
      if (statusFilter) params.set("status", statusFilter);
      if (priorityFilter) params.set("priority", priorityFilter);
      if (globalSearch.trim()) params.set("search", globalSearch.trim());
      const qs = params.toString();
      return apiRequest<StaffTaskItem[]>(`/staff/tasks${qs ? `?${qs}` : ""}`);
    },
  });

  const assignmentsQuery = useQuery({
    queryKey: ["staff-claim-assignments", globalSearch],
    queryFn: () => {
      const qs = globalSearch.trim() ? `?search=${encodeURIComponent(globalSearch.trim())}` : "";
      return apiRequest<
        {
          id: string;
          claim_id: string;
          claim_reference: string;
          insurance_type: string;
          vehicle_registration: string | null;
          incident_date: string | null;
          assignment_status: string;
          claim_status: string | null;
          priority: string;
          assigned_at: string | null;
        }[]
      >(`/staff/assignments${qs}`);
    },
  });

  const assignmentActionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "accept" | "start" | "complete" }) =>
      apiRequest(`/staff/assignments/${id}/${action}`, { method: "POST" }),
    onSuccess: () => {
      setFeedback("Claim assignment status updated.");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-claim-assignments"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to update assignment.");
    },
  });

  const detailQuery = useQuery({
    queryKey: ["staff-task-detail", selectedTaskId],
    queryFn: () => apiRequest<StaffTaskDetail>(`/staff/tasks/${selectedTaskId}`),
    enabled: Boolean(selectedTaskId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<StaffTaskItem>("/staff/tasks", {
        method: "POST",
        body: JSON.stringify({
          title: newTitle,
          insurance_type: newInsuranceType,
          priority: newPriority,
          related_reference: newRef,
        }),
      }),
    onSuccess: (created) => {
      setNewTitle("");
      setNewRef("");
      setSelectedTaskId(created.id);
      setFeedback(`Task ${created.task_reference} created.`);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["staff-dashboard"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to create task.");
    },
  });

  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest<StaffTaskItem>(`/staff/tasks/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status, note: `Updated via My Tasks to ${status}` }),
      }),
    onSuccess: (updated) => {
      setFeedback(`Task ${updated.task_reference} moved to ${updated.status}.`);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["staff-task-detail", updated.id] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Status update failed.");
    },
  });

  const noteMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest(`/staff/tasks/${id}/notes`, {
        method: "POST",
        body: JSON.stringify({ note_text: noteText, visibility: "staff_only" }),
      }),
    onSuccess: () => {
      setNoteText("");
      setFeedback("Internal note recorded.");
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-task-detail", selectedTaskId] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to add note.");
    },
  });

  const escalateMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<StaffTaskItem>(`/staff/tasks/${id}/escalate`, {
        method: "POST",
        body: JSON.stringify({ reason: escalateReason }),
      }),
    onSuccess: (updated) => {
      setEscalateReason("");
      setFeedback(`Escalation recorded for ${updated.task_reference}.`);
      setErrorMsg(null);
      void queryClient.invalidateQueries({ queryKey: ["staff-tasks"] });
      void queryClient.invalidateQueries({ queryKey: ["staff-task-detail", updated.id] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Escalation failed.");
    },
  });

  return (
    <div className="space-y-6">
      {feedback && (
        <Alert>
          <AlertDescription>{feedback}</AlertDescription>
        </Alert>
      )}
      {errorMsg && (
        <Alert variant="destructive">
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>{errorMsg}</AlertDescription>
        </Alert>
      )}

      {/* Assigned Motor Claims Queue */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Assigned Claims Queue</CardTitle>
          <CardDescription>
            Claims automatically or manually assigned to you by AutoInsure AI
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2.5">
          {assignmentsQuery.isLoading ? (
            <p className="text-sm text-muted-foreground">Loading assigned claims...</p>
          ) : (assignmentsQuery.data ?? []).length === 0 ? (
            <p className="text-sm text-muted-foreground">No claims currently assigned to you.</p>
          ) : (
            (assignmentsQuery.data ?? []).map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-xs"
              >
                <div>
                  <p className="font-mono font-semibold">{a.claim_reference}</p>
                  <p className="text-muted-foreground">
                    {a.insurance_type.toUpperCase()} • Vehicle: {a.vehicle_registration ?? "N/A"} •
                    Claim Status: {a.claim_status ?? "submitted"}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline">{a.priority}</Badge>
                  <Badge variant="secondary">{a.assignment_status}</Badge>
                  {a.assignment_status === "assigned" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => assignmentActionMutation.mutate({ id: a.id, action: "accept" })}
                    >
                      Accept
                    </Button>
                  )}
                  {a.assignment_status === "accepted" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => assignmentActionMutation.mutate({ id: a.id, action: "start" })}
                    >
                      Start Work
                    </Button>
                  )}
                  {a.assignment_status === "in_progress" && (
                    <Button
                      size="sm"
                      onClick={() => assignmentActionMutation.mutate({ id: a.id, action: "complete" })}
                    >
                      Complete
                    </Button>
                  )}
                  <Button asChild size="sm" variant="ghost">
                    <Link to="/staff/claims">Open Claim</Link>
                  </Button>
                </div>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      {/* Quick Task Creation + Filters */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">My Tasks Queue</CardTitle>
          <CardDescription>
            Filter by insurance line, status, or priority, or log a new operational task
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-4">
            <div>
              <Label htmlFor="task-filter-ins">Insurance Type</Label>
              <select
                id="task-filter-ins"
                value={insuranceFilter}
                onChange={(e) => setInsuranceFilter(e.target.value)}
                className="mt-1 flex h-9 w-full rounded-md border bg-background px-3 text-sm"
              >
                <option value="">All Lines</option>
                <option value="motor">Motor</option>
                <option value="health">Health</option>
                <option value="life">Life</option>
                <option value="general">General</option>
              </select>
            </div>
            <div>
              <Label htmlFor="task-filter-status">Status</Label>
              <select
                id="task-filter-status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="mt-1 flex h-9 w-full rounded-md border bg-background px-3 text-sm"
              >
                <option value="">All Statuses</option>
                <option value="new">New</option>
                <option value="assigned">Assigned</option>
                <option value="in_progress">In Progress</option>
                <option value="waiting_for_documents">Waiting for Documents</option>
                <option value="escalated">Escalated</option>
                <option value="completed">Completed</option>
              </select>
            </div>
            <div>
              <Label htmlFor="task-filter-prio">Priority</Label>
              <select
                id="task-filter-prio"
                value={priorityFilter}
                onChange={(e) => setPriorityFilter(e.target.value)}
                className="mt-1 flex h-9 w-full rounded-md border bg-background px-3 text-sm"
              >
                <option value="">All Priorities</option>
                <option value="urgent">Urgent</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>

          <form
            className="grid gap-2 border-t pt-4 sm:grid-cols-5"
            onSubmit={(e) => {
              e.preventDefault();
              if (newTitle.trim().length >= 3) createMutation.mutate();
            }}
          >
            <Input
              placeholder="New task title..."
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              className="sm:col-span-2"
            />
            <Input
              placeholder="Related Ref (CLM-...)"
              value={newRef}
              onChange={(e) => setNewRef(e.target.value)}
            />
            <div className="flex gap-2">
              <select
                aria-label="New task insurance type"
                value={newInsuranceType}
                onChange={(e) =>
                  setNewInsuranceType(e.target.value as "motor" | "health" | "life" | "general")
                }
                className="flex h-9 w-full rounded-md border bg-background px-2 text-xs"
              >
                <option value="motor">Motor</option>
                <option value="health">Health</option>
                <option value="life">Life</option>
                <option value="general">General</option>
              </select>
              <select
                aria-label="New task priority"
                value={newPriority}
                onChange={(e) =>
                  setNewPriority(e.target.value as "low" | "medium" | "high" | "urgent")
                }
                className="flex h-9 w-full rounded-md border bg-background px-2 text-xs"
              >
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
                <option value="low">Low</option>
              </select>
            </div>
            <Button type="submit" disabled={createMutation.isPending || newTitle.trim().length < 3}>
              <Plus className="mr-1.5 h-4 w-4" />
              Add Task
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Task List & Detail Split */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Assigned Work Items</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {tasksQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading tasks...</p>
            ) : tasksQuery.isError ? (
              <p className="text-sm text-destructive">Failed to load tasks.</p>
            ) : (tasksQuery.data ?? []).length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No tasks match your current filters.
              </p>
            ) : (
              (tasksQuery.data ?? []).map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setSelectedTaskId(t.id)}
                  className={`flex w-full items-center justify-between rounded-md border p-3 text-left text-sm transition-colors hover:bg-muted/50 ${
                    selectedTaskId === t.id ? "border-primary bg-primary/5" : ""
                  }`}
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium">
                      <span className="font-mono text-xs text-muted-foreground">
                        {t.task_reference}
                      </span>{" "}
                      {t.title}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {t.insurance_type.toUpperCase()} • {t.related_reference || "General"}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <Badge variant={t.priority === "urgent" ? "destructive" : "outline"}>
                      {t.priority}
                    </Badge>
                    <Badge variant="secondary">{t.status}</Badge>
                  </div>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Task Details &amp; History</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {!selectedTaskId ? (
              <p className="text-sm text-muted-foreground">
                Select a task from the list to view details, update status, add internal notes, or
                request supervisor assistance.
              </p>
            ) : detailQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading task details...</p>
            ) : detailQuery.data ? (
              <>
                <div className="space-y-1 border-b pb-3">
                  <p className="font-mono text-xs text-muted-foreground">
                    {detailQuery.data.task.task_reference}
                  </p>
                  <h3 className="font-semibold">{detailQuery.data.task.title}</h3>
                  <p className="text-xs text-muted-foreground">
                    Status: <strong>{detailQuery.data.task.status}</strong> • Priority:{" "}
                    <strong>{detailQuery.data.task.priority}</strong>
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  {(["in_progress", "waiting_for_documents", "completed"] as const).map((st) => (
                    <Button
                      key={st}
                      size="sm"
                      variant="outline"
                      disabled={statusMutation.isPending}
                      onClick={() => statusMutation.mutate({ id: detailQuery.data.task.id, status: st })}
                    >
                      Mark {st.replace(/_/g, " ")}
                    </Button>
                  ))}
                </div>

                <div className="space-y-2">
                  <Label htmlFor="task-note-input">Add Internal Note</Label>
                  <div className="flex gap-2">
                    <Input
                      id="task-note-input"
                      value={noteText}
                      onChange={(e) => setNoteText(e.target.value)}
                      placeholder="Internal staff observation..."
                    />
                    <Button
                      size="sm"
                      disabled={noteMutation.isPending || noteText.trim().length < 2}
                      onClick={() => noteMutation.mutate(detailQuery.data.task.id)}
                    >
                      <Send className="h-4 w-4" />
                    </Button>
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="task-escalate-input">Request Supervisor Assistance</Label>
                  <div className="flex gap-2">
                    <Input
                      id="task-escalate-input"
                      value={escalateReason}
                      onChange={(e) => setEscalateReason(e.target.value)}
                      placeholder="Reason for supervisor escalation..."
                    />
                    <Button
                      size="sm"
                      variant="destructive"
                      disabled={escalateMutation.isPending || escalateReason.trim().length < 5}
                      onClick={() => escalateMutation.mutate(detailQuery.data.task.id)}
                    >
                      Escalate
                    </Button>
                  </div>
                </div>

                <div className="space-y-2 border-t pt-3">
                  <p className="text-xs font-semibold uppercase text-muted-foreground">
                    Notes &amp; Audit History
                  </p>
                  {detailQuery.data.notes.map((n) => (
                    <div key={n.id} className="rounded bg-muted/50 p-2 text-xs">
                      <p>{n.note_text}</p>
                    </div>
                  ))}
                  {detailQuery.data.events.map((ev) => (
                    <div key={ev.id} className="text-xs text-muted-foreground">
                      <span className="font-mono">{ev.event_type}</span>: {ev.note}
                    </div>
                  ))}
                </div>
              </>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
