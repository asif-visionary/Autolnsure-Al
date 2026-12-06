import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Clock,
  FileCheck2,
  ShieldAlert,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatPaiseINR } from "@/lib/formatters";
import type { StaffDashboardOverview } from "@/types/staff";

export function StaffOverviewSection({
  data,
  isLoading,
  error,
  onRetry,
}: {
  data: StaffDashboardOverview | undefined;
  isLoading: boolean;
  error: Error | null;
  onRetry: () => void;
}) {
  if (isLoading) {
    return (
      <div className="space-y-4" role="status" aria-label="Loading staff overview">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <Card key={i}>
              <CardContent className="pt-6">
                <div className="h-4 w-24 animate-pulse rounded bg-muted" />
                <div className="mt-3 h-7 w-16 animate-pulse rounded bg-muted" />
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <Alert variant="destructive">
        <AlertTriangle className="h-4 w-4" />
        <AlertTitle>Unable to load Staff Overview</AlertTitle>
        <AlertDescription className="flex items-center justify-between gap-4">
          <span>{error?.message ?? "Dashboard service is temporarily unavailable."}</span>
          <Button size="sm" variant="outline" onClick={onRetry}>
            Retry
          </Button>
        </AlertDescription>
      </Alert>
    );
  }

  return (
    <div className="space-y-6">
      {/* Dynamic KPI Cards */}
      <section aria-label="Operational KPIs" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Assigned Tasks
            </CardTitle>
            <ClipboardList className="h-4 w-4 text-primary" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">{data.kpis.assigned_tasks}</div>
            <p className="text-xs text-muted-foreground">Active items in your queue</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Pending Reviews
            </CardTitle>
            <Clock className="h-4 w-4 text-amber-600" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">{data.kpis.pending_reviews}</div>
            <p className="text-xs text-muted-foreground">Claims, applications &amp; documents</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Escalated Cases
            </CardTitle>
            <ShieldAlert className="h-4 w-4 text-destructive" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">{data.kpis.escalated_cases}</div>
            <p className="text-xs text-muted-foreground">Awaiting supervisor or specialist</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Completed Today
            </CardTitle>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" aria-hidden="true" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold tabular-nums">{data.kpis.completed_today}</div>
            <p className="text-xs text-muted-foreground">Resolved since 00:00 UTC</p>
          </CardContent>
        </Card>
      </section>

      {/* Main Operations Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* My Assigned Tasks */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-base">My Assigned Tasks</CardTitle>
              <CardDescription>Prioritized operational work items</CardDescription>
            </div>
            <Link to="/staff/tasks" className="text-xs font-medium text-primary hover:underline">
              View all
            </Link>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {data.assigned_tasks.length === 0 ? (
              <p className="text-sm text-muted-foreground">No tasks currently assigned to you.</p>
            ) : (
              data.assigned_tasks.slice(0, 5).map((task) => (
                <div
                  key={task.id}
                  className="flex items-center justify-between rounded-md border p-2.5 text-sm"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium">
                      <span className="font-mono text-xs text-muted-foreground">
                        {task.task_reference}
                      </span>{" "}
                      {task.title}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {task.insurance_type.toUpperCase()} • {task.task_category}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <Badge variant={task.priority === "urgent" ? "destructive" : "outline"}>
                      {task.priority}
                    </Badge>
                    <Badge variant="secondary">{task.status}</Badge>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Urgent Cases & Upcoming Deadlines */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Urgent Cases &amp; Deadlines</CardTitle>
            <CardDescription>SLA-sensitive items requiring immediate attention</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {data.urgent_cases.length === 0 && data.upcoming_deadlines.length === 0 ? (
              <p className="text-sm text-muted-foreground">No urgent escalations or imminent deadlines.</p>
            ) : (
              <>
                {data.urgent_cases.slice(0, 3).map((u) => (
                  <div
                    key={u.id}
                    className="flex items-center justify-between rounded-md border border-destructive/30 bg-destructive/5 p-2.5 text-sm"
                  >
                    <span className="truncate font-medium">
                      {u.task_reference} — {u.title}
                    </span>
                    <Badge variant="destructive">{u.status}</Badge>
                  </div>
                ))}
                {data.upcoming_deadlines.slice(0, 3).map((d) => (
                  <div
                    key={d.task_id}
                    className="flex items-center justify-between rounded-md border p-2.5 text-xs"
                  >
                    <span className="truncate font-medium">{d.title}</span>
                    <span className="font-mono text-muted-foreground">
                      Due {new Date(d.due_at).toLocaleDateString()}
                    </span>
                  </div>
                ))}
              </>
            )}
          </CardContent>
        </Card>

        {/* Recently Updated Claims */}
        {data.recent_claims.length > 0 && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base">Recently Updated Claims</CardTitle>
                <CardDescription>Multi-line claims queue</CardDescription>
              </div>
              <Link to="/staff/claims" className="text-xs font-medium text-primary hover:underline">
                Open workspace
              </Link>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {data.recent_claims.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between rounded-md border p-2.5 text-sm"
                >
                  <div>
                    <p className="font-mono text-xs font-semibold">{c.claim_reference}</p>
                    <p className="text-xs text-muted-foreground">
                      {c.insurance_type.toUpperCase()} • {c.accident_type} • Est.{" "}
                      {c.customer_estimated_amount_paise
                        ? formatPaiseINR(c.customer_estimated_amount_paise)
                        : "N/A"}
                    </p>
                  </div>
                  <Badge variant={c.fraud_review_flagged ? "destructive" : "secondary"}>
                    {c.internal_status}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {/* Pending Applications */}
        {data.pending_applications.length > 0 && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base">Pending Applications</CardTitle>
                <CardDescription>Underwriting &amp; policy issuance queue</CardDescription>
              </div>
              <Link
                to="/staff/applications"
                className="text-xs font-medium text-primary hover:underline"
              >
                Open workspace
              </Link>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {data.pending_applications.map((a) => (
                <div
                  key={a.id}
                  className="flex items-center justify-between rounded-md border p-2.5 text-sm"
                >
                  <div>
                    <p className="font-mono text-xs font-semibold">{a.application_reference}</p>
                    <p className="text-xs text-muted-foreground">
                      {a.insurance_type.toUpperCase()} • {a.product_name} •{" "}
                      {formatPaiseINR(a.coverage_amount_paise)}
                    </p>
                  </div>
                  <Badge variant="outline">{a.status}</Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {/* Document Verification Queue */}
        {data.document_queue.length > 0 && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <FileCheck2 className="h-4 w-4 text-primary" aria-hidden="true" />
                  Document Verification Queue
                </CardTitle>
                <CardDescription>PaddleOCR extractions awaiting review</CardDescription>
              </div>
              <Link
                to="/staff/documents"
                className="text-xs font-medium text-primary hover:underline"
              >
                Verify docs
              </Link>
            </CardHeader>
            <CardContent className="space-y-2">
              {data.document_queue.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between rounded-md border p-2.5 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium">{doc.original_filename}</p>
                    <p className="text-muted-foreground">
                      {doc.document_type} • OCR: {doc.ocr_status}
                    </p>
                  </div>
                  <Badge variant={doc.inconsistency_alert ? "destructive" : "secondary"}>
                    {doc.verification_status}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {/* AI-Generated Risk Alerts */}
        {data.fraud_alerts.length > 0 && (
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base">AI-Generated Risk Alerts</CardTitle>
                <CardDescription>Advisory anomaly indicators (never proof of fraud)</CardDescription>
              </div>
              <Link to="/staff/fraud" className="text-xs font-medium text-primary hover:underline">
                Investigate
              </Link>
            </CardHeader>
            <CardContent className="space-y-2">
              {data.fraud_alerts.map((f) => (
                <div
                  key={f.claim_id}
                  className="flex items-center justify-between rounded-md border p-2.5 text-xs"
                >
                  <div>
                    <p className="font-mono font-semibold">{f.claim_reference}</p>
                    <p className="text-muted-foreground">
                      Score: {f.risk_score.toFixed(2)} ({f.risk_category})
                    </p>
                  </div>
                  <Badge variant={f.risk_category === "elevated" ? "destructive" : "outline"}>
                    {f.risk_category}
                  </Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        )}
      </div>

      {/* Recent Staff Activity */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Recent Staff Activity</CardTitle>
          <CardDescription>Your latest audited operations</CardDescription>
        </CardHeader>
        <CardContent>
          {data.recent_activity.length === 0 ? (
            <p className="text-sm text-muted-foreground">No recent activity recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {data.recent_activity.map((act) => (
                <div
                  key={act.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2 text-xs"
                >
                  <span>
                    <strong className="font-mono">{act.action}</strong> on {act.resource_type} (
                    {act.resource_id.slice(0, 8)})
                  </span>
                  <span className="text-muted-foreground">
                    {new Date(act.created_at).toLocaleString()}
                  </span>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
