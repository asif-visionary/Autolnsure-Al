import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import { ROLE_NAV_MENUS } from "@/lib/navigation";
import { getRoleDisplayName } from "@/lib/roles";

interface StaffClaimQueueItem {
  id: string;
  claim_number: string;
  accident_type: string;
  internal_status: string;
  customer_estimated_amount_paise: number | null;
  latest_prediction_paise: number | null;
  fraud_review_flagged: boolean;
}

interface FraudRiskItem {
  claim_id: string;
  claim_number: string;
  risk_score: number;
  risk_category: string;
  scoring_method: string;
  detected_anomalies: string[];
  disclaimer: string;
}

interface FinanceReserveResponse {
  open_claims_count: number;
  portfolio_reserve_paise: number;
  portfolio_lower_bound_paise: number;
  portfolio_upper_bound_paise: number;
  captured_payments_count: number;
  captured_payments_total_paise: number;
  refunds_count: number;
  disclaimer: string;
}

interface AdminOverviewResponse {
  users_by_role: Record<string, number>;
  total_policies: number;
  total_claims: number;
  model_versions: { model_name: string; version: string; algorithm: string; deployment_status: string }[];
}

type LegacyStaffRole = "claims_officer" | "fraud_investigator" | "finance_manager" | "admin";

const ROLE_CONFIG: Record<
  LegacyStaffRole,
  {
    title: string;
    subtitle: string;
    governanceTitle: string;
    governanceBody: string;
  }
> = {
  claims_officer: {
    title: "Claims Officer Dashboard",
    subtitle:
      "Review assigned motor claims, verify uploaded documents, inspect advisory AI estimates, and record human settlement decisions.",
    governanceTitle: "Human Decision Authority",
    governanceBody:
      "AI claim amount predictions, damage assessments, and explanations are strictly advisory. Claims Officers retain full decision-making authority.",
  },
  fraud_investigator: {
    title: "Fraud Investigator Dashboard",
    subtitle:
      "Review anomaly alerts, manage active investigation cases, inspect supporting evidence, and maintain investigative audit trails.",
    governanceTitle: "Advisory Risk Indicator Notice",
    governanceBody:
      "Model-generated fraud alerts and risk scores highlight patterns for human review only and must never be treated as proof of fraud or automatic wrongdoing.",
  },
  finance_manager: {
    title: "Finance Manager Dashboard",
    subtitle:
      "Monitor claim reserves, reserve forecasts, Razorpay payment/refund events, settlement records, and financial reconciliation.",
    governanceTitle: "Live Payment vs. Simulated Finance Boundary",
    governanceBody:
      "Razorpay Test Mode payment and webhook events are separated from decision-support reserve projections and settlement workflows.",
  },
  admin: {
    title: "Administrator Dashboard",
    subtitle:
      "Manage role assignments, staff provisioning, product rules, AI model governance, integration health, and platform audit logs.",
    governanceTitle: "Server-Side Authorization Boundary",
    governanceBody:
      "Administrative actions are enforced by FastAPI server-side RBAC and PostgreSQL RLS. Public registration never provisions staff or admin roles.",
  },
};

export function StaffDashboardPage({ role }: { role: LegacyStaffRole }) {
  const { authContext, session } = useAuth();
  const queryClient = useQueryClient();
  const cfg = ROLE_CONFIG[role];
  const menuItems = ROLE_NAV_MENUS[role];
  const [decisionNote, setDecisionNote] = useState<string | null>(null);

  const claimsQuery = useQuery({
    queryKey: ["staff-claims", role],
    queryFn: () => apiRequest<StaffClaimQueueItem[]>("/staff/claims"),
    enabled: Boolean(session) && role === "claims_officer",
  });

  const fraudQuery = useQuery({
    queryKey: ["staff-fraud", role],
    queryFn: () => apiRequest<FraudRiskItem[]>("/staff/fraud/assessments"),
    enabled: Boolean(session) && role === "fraud_investigator",
  });

  const financeQuery = useQuery({
    queryKey: ["staff-finance", role],
    queryFn: () => apiRequest<FinanceReserveResponse>("/staff/finance/reserves"),
    enabled: Boolean(session) && role === "finance_manager",
  });

  const adminQuery = useQuery({
    queryKey: ["staff-admin", role],
    queryFn: () => apiRequest<AdminOverviewResponse>("/staff/admin/overview"),
    enabled: Boolean(session) && role === "admin",
  });

  const decisionMutation = useMutation({
    mutationFn: ({ claimId, decision }: { claimId: string; decision: "approved" | "rejected" }) =>
      apiRequest(`/staff/claims/${claimId}/decision`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reason: `Claims Officer recorded ${decision} after human review.`,
        }),
      }),
    onSuccess: (_res, vars) => {
      setDecisionNote(`Claim decision '${vars.decision}' recorded and audit-logged.`);
      void queryClient.invalidateQueries({ queryKey: ["staff-claims"] });
    },
  });

  return (
    <AppShell title={cfg.title}>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold tracking-tight">
              Welcome, {authContext?.display_name || getRoleDisplayName(role)}
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">{cfg.subtitle}</p>
          </div>
          <Badge variant="outline">{getRoleDisplayName(role)}</Badge>
        </div>

        <Alert variant="info">
          <AlertTriangle className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>{cfg.governanceTitle}</AlertTitle>
          <AlertDescription>{cfg.governanceBody}</AlertDescription>
        </Alert>

        {decisionNote && (
          <Alert>
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            <AlertDescription>{decisionNote}</AlertDescription>
          </Alert>
        )}

        {/* Role-specific live API section */}
        {role === "claims_officer" && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Live Claims Decision Queue</CardTitle>
              <CardDescription>Human officer decision required for pending claims.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {claimsQuery.isLoading ? (
                <p className="text-sm text-muted-foreground">Loading claims queue...</p>
              ) : claimsQuery.isError ? (
                <p className="text-sm text-destructive">Unable to load claims queue.</p>
              ) : !(claimsQuery.data ?? []).length ? (
                <p className="text-sm text-muted-foreground">No claims currently in queue.</p>
              ) : (
                (claimsQuery.data ?? []).slice(0, 5).map((c) => (
                  <div key={c.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm">
                    <div>
                      <p className="font-medium">{c.claim_number} · {c.accident_type}</p>
                      <p className="text-xs text-muted-foreground">
                        Status: {c.internal_status} · AI Estimate:{" "}
                        {c.latest_prediction_paise ? formatPaiseINR(c.latest_prediction_paise) : "Not run"}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={decisionMutation.isPending}
                        onClick={() => decisionMutation.mutate({ claimId: c.id, decision: "approved" })}
                      >
                        Approve
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={decisionMutation.isPending}
                        onClick={() => decisionMutation.mutate({ claimId: c.id, decision: "rejected" })}
                      >
                        Reject
                      </Button>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        )}

        {role === "fraud_investigator" && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">IsolationForest &amp; Rule Anomaly Alerts</CardTitle>
              <CardDescription>Advisory risk indicators for investigator verification.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {fraudQuery.isLoading ? (
                <p className="text-sm text-muted-foreground">Running fraud risk screening...</p>
              ) : fraudQuery.isError ? (
                <p className="text-sm text-destructive">Unable to load fraud assessments.</p>
              ) : !(fraudQuery.data ?? []).length ? (
                <p className="text-sm text-muted-foreground">No claims available for anomaly screening.</p>
              ) : (
                (fraudQuery.data ?? []).slice(0, 5).map((f) => (
                  <div key={f.claim_id} className="rounded-lg border p-3 text-sm">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{f.claim_number}</span>
                      <Badge variant={f.risk_category === "elevated" ? "destructive" : "secondary"}>
                        {f.risk_category} ({f.risk_score})
                      </Badge>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {f.detected_anomalies.join(" · ") || "No anomalies flagged"} ({f.scoring_method})
                    </p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        )}

        {role === "finance_manager" && financeQuery.data && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Portfolio Reserve &amp; Payment Summary</CardTitle>
              <CardDescription>{financeQuery.data.disclaimer}</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-3 text-sm">
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">Open Claims Reserve Estimate</p>
                <p className="text-lg font-bold">{formatPaiseINR(financeQuery.data.portfolio_reserve_paise)}</p>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">Captured Razorpay Payments</p>
                <p className="text-lg font-bold">{formatPaiseINR(financeQuery.data.captured_payments_total_paise)}</p>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">Open Claims / Refunds</p>
                <p className="text-lg font-bold">
                  {financeQuery.data.open_claims_count} / {financeQuery.data.refunds_count}
                </p>
              </div>
            </CardContent>
          </Card>
        )}

        {role === "admin" && adminQuery.data && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Platform Administration Snapshot</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-3 text-sm">
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">Total Policies</p>
                <p className="text-lg font-bold">{adminQuery.data.total_policies}</p>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">Total Claims</p>
                <p className="text-lg font-bold">{adminQuery.data.total_claims}</p>
              </div>
              <div className="rounded-lg border p-3">
                <p className="text-xs text-muted-foreground">Registered Roles</p>
                <p className="text-xs font-medium">{JSON.stringify(adminQuery.data.users_by_role)}</p>
              </div>
            </CardContent>
          </Card>
        )}

        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {menuItems
            .filter((item) => item.label !== "Profile and Settings" && item.label !== "Notifications")
            .map((item) => {
              const Icon = item.icon;
              return (
                <Card key={item.to}>
                  <CardHeader className="pb-2">
                    <div className="flex items-center gap-2 text-primary">
                      <Icon className="h-4 w-4" aria-hidden="true" />
                      <CardTitle className="text-base">{item.label}</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <CardDescription className="text-xs">
                      {item.children
                        ? `Sub-queues: ${item.children.map((c) => c.label).join(", ")}.`
                        : `Authorized ${getRoleDisplayName(role)} workspace module.`}
                    </CardDescription>
                  </CardContent>
                </Card>
              );
            })}
        </div>

        <Card className="border-dashed">
          <CardHeader className="pb-2">
            <div className="flex items-center gap-2 text-muted-foreground">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              <CardTitle className="text-sm">Role-Isolated Session Active</CardTitle>
            </div>
          </CardHeader>
          <CardContent>
            <CardDescription className="text-xs">
              Authenticated as {authContext?.email || "staff"} with trusted backend role{" "}
              <code>{authContext?.role || role}</code>.
            </CardDescription>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
