import { Link } from "react-router-dom";
import { AlertTriangle, BarChart3, Cpu, Landmark, ShieldAlert } from "lucide-react";
import { PublicHeader } from "@/components/PublicHeader";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { usePageMeta } from "@/lib/seo";

const SOLUTIONS = [
  {
    id: "estimator",
    title: "AI Claim Amount Estimator",
    status: "Advisory Prototype",
    icon: Cpu,
    description:
      "Produces indicative repair-range estimates and feature explanations from claim metadata and uploaded evidence. Final settlement authority always remains with a licensed Claims Officer.",
  },
  {
    id: "intelligence",
    title: "Insurance Claims Intelligence",
    status: "Implemented Role Portal",
    icon: BarChart3,
    description:
      "Provides Claims Officers with structured queues, document verification status, and audit-logged decision workflows without exposing internal scores to customers.",
  },
  {
    id: "fraud",
    title: "Fraud Risk Detection & Analytics",
    status: "Advisory Risk Indicator",
    icon: ShieldAlert,
    description:
      "Highlights anomalous claim patterns for Fraud Investigators to review alongside evidence. Model-generated risk flags are investigative indicators, never proof of fraud.",
  },
  {
    id: "reserves",
    title: "Insurance Reserve Prediction",
    status: "Simulated / Planned Analytics",
    icon: Landmark,
    description:
      "Supports Finance Managers with reserve forecasting concepts while strictly separating live Razorpay payment/webhook records from simulated finance and settlement projections.",
  },
];

export function EnterprisePage() {
  usePageMeta({
    title: "Enterprise Solutions — Claims, Fraud & Reserve Intelligence | AutoInsure AI",
    description:
      "Explore AutoInsure AI Enterprise Solutions: role-scoped dashboards for Claims Officers, Fraud Investigators, Finance Managers, and Administrators.",
    canonicalPath: "/enterprise",
  });

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />
      <main className="mx-auto max-w-6xl space-y-10 px-4 py-10 sm:px-6">
        <section className="space-y-3">
          <Badge variant="outline">Enterprise Solutions</Badge>
          <h1 className="text-3xl font-bold tracking-tight">
            Claims Intelligence, Fraud Analysis &amp; Reserve Forecasting
          </h1>
          <p className="max-w-3xl text-base text-muted-foreground">
            Role-isolated operational dashboards built on PostgreSQL Row Level Security, FastAPI
            RBAC, and human-supervised AI assistance.
          </p>
        </section>

        <Alert variant="info">
          <AlertTriangle className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Transparency Notice: Live vs. Advisory &amp; Simulated Capabilities</AlertTitle>
          <AlertDescription>
            Authentication, RBAC, PostgreSQL RLS, Razorpay Test Mode payments, Overpass/OSRM
            mapping, and India PIN code lookup are live integrations. AI claim estimates, fraud
            anomaly flags, and reserve forecasts are advisory/simulated decision-support tools and
            never execute autonomous claim approvals or payouts.
          </AlertDescription>
        </Alert>

        <section id="analytics" className="grid gap-6 md:grid-cols-2">
          {SOLUTIONS.map((item) => {
            const Icon = item.icon;
            return (
              <Card key={item.id} id={item.id}>
                <CardHeader className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <Icon className="h-5 w-5 text-primary" aria-hidden="true" />
                    <Badge variant="secondary">{item.status}</Badge>
                  </div>
                  <CardTitle className="text-lg">{item.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <CardDescription className="text-sm leading-relaxed">
                    {item.description}
                  </CardDescription>
                </CardContent>
              </Card>
            );
          })}
        </section>

        <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-6">
          <div className="space-y-1">
            <h2 className="text-lg font-semibold">Access Role-Specific Enterprise Dashboards</h2>
            <p className="text-sm text-muted-foreground">
              Staff and administrator accounts are provisioned through authorized admin workflows and
              routed automatically upon sign-in.
            </p>
          </div>
          <Button asChild>
            <Link to="/login">Sign In to Staff Portal</Link>
          </Button>
        </section>
      </main>
    </div>
  );
}
