import { Link } from "react-router-dom";
import { Bot, Cpu, Eye, ShieldCheck, Sparkles, UserCheck } from "lucide-react";
import { PublicHeader } from "@/components/PublicHeader";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { usePageMeta } from "@/lib/seo";

const LAYERS = [
  {
    step: "1. Perception Layer",
    icon: Eye,
    description:
      "Ingests structured vehicle, policy, PIN code, geospatial (OSRM/Overpass), and claim document inputs with strict schema validation and quarantined file scanning.",
  },
  {
    step: "2. Decision Layer",
    icon: Cpu,
    description:
      "Evaluates coverage rules, deterministic pricing in integer paise, indicative claim estimation, and risk signals while enforcing role boundaries and policy state machines.",
  },
  {
    step: "3. Action Layer",
    icon: Sparkles,
    description:
      "Executes authorized customer workflows — roadside dispatch, Razorpay order verification, receipt generation, and InsureMate explanations — without autonomous payouts.",
  },
  {
    step: "4. Learning Layer",
    icon: Bot,
    description:
      "Captures audit trails, human officer overrides, and feedback signals to improve explanatory clarity and operational metrics under human governance.",
  },
];

export function WhyAutoInsurePage() {
  usePageMeta({
    title: "Why AutoInsure AI? — Four-Layer Agentic Architecture & Oversight",
    description:
      "Learn how AutoInsure AI combines Perception, Decision, Action, and Learning layers with strict human oversight and transparent motor insurance workflows.",
    canonicalPath: "/why-autoinsure",
  });

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />
      <main className="mx-auto max-w-6xl space-y-10 px-4 py-10 sm:px-6">
        <section className="space-y-3">
          <Badge variant="outline">Platform Architecture</Badge>
          <h1 className="text-3xl font-bold tracking-tight">
            Why AutoInsure AI? Transparent, Human-Supervised Insurance Intelligence
          </h1>
          <p className="max-w-3xl text-base text-muted-foreground">
            AutoInsure AI is designed for regulated motor insurance workflows where AI accelerates
            clarity and triage while licensed humans and deterministic server rules retain final
            control.
          </p>
        </section>

        <section className="space-y-4">
          <h2 className="text-xl font-semibold">Four-Layer Agentic Architecture</h2>
          <div className="grid gap-6 md:grid-cols-2">
            {LAYERS.map((layer) => {
              const Icon = layer.icon;
              return (
                <Card key={layer.step}>
                  <CardHeader className="pb-2">
                    <div className="flex items-center gap-2 text-primary">
                      <Icon className="h-5 w-5" aria-hidden="true" />
                      <CardTitle className="text-lg">{layer.step}</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <CardDescription className="text-sm leading-relaxed">
                      {layer.description}
                    </CardDescription>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </section>

        <section id="insuremate" className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <UserCheck className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">Human Oversight &amp; Zero Autonomous Decisions</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              InsureMate AI and claim estimators never invent policy coverage, approve or reject
              claims, or trigger payments. Every staff decision is attributed and logged.
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <ShieldCheck className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">Customer Isolation &amp; Privacy by Design</CardTitle>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">
              Every customer endpoint enforces ownership checks and PostgreSQL Row Level Security.
              Internal fraud scores, investigator notes, and reserve forecasts are never exposed to
              customer APIs.
            </CardContent>
          </Card>
        </section>

        <div className="flex flex-wrap gap-3">
          <Button asChild>
            <Link to="/register">Get Started as a Customer</Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/knowledge-hub">Browse Insurance Knowledge Hub</Link>
          </Button>
        </div>
      </main>
    </div>
  );
}
