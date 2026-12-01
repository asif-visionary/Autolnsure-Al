import { Link } from "react-router-dom";
import { ClipboardList, HelpCircle, LifeBuoy, MessageSquareWarning } from "lucide-react";
import { PublicHeader } from "@/components/PublicHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { usePageMeta } from "@/lib/seo";

export function PublicSupportPage() {
  usePageMeta({
    title: "Help Center & Support — AutoInsure AI",
    description:
      "Get help with AutoInsure AI motor policies, claims filing, payment verification, and issue reporting.",
    canonicalPath: "/support-center",
  });

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />
      <main className="mx-auto max-w-5xl space-y-8 px-4 py-10 sm:px-6">
        <section className="space-y-3">
          <h1 className="text-3xl font-bold tracking-tight">AutoInsure AI Help Center</h1>
          <p className="max-w-2xl text-base text-muted-foreground">
            Find answers to common motor insurance questions or sign in to submit a tracked
            support ticket or grievance from your account.
          </p>
        </section>

        <section className="grid gap-6 md:grid-cols-2">
          <Card id="contact">
            <CardHeader>
              <LifeBuoy className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">Contact Support</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <CardDescription>
                Signed-in policyholders can create and track support tickets directly inside the
                Customer Support portal.
              </CardDescription>
              <Button asChild size="sm">
                <Link to="/support">Open Support Portal</Link>
              </Button>
            </CardContent>
          </Card>

          <Card id="claims-help">
            <CardHeader>
              <ClipboardList className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">Claims Help</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <CardDescription>
                Review step-by-step accident safety guidance or sign in to file and track a motor
                insurance claim.
              </CardDescription>
              <Button asChild size="sm" variant="outline">
                <Link to="/claims">Go to Claims</Link>
              </Button>
            </CardContent>
          </Card>

          <Card id="report-issue">
            <CardHeader>
              <MessageSquareWarning className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">Report an Issue / Grievance</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <CardDescription>
                Policyholders can escalate claim or billing issues through the formal Grievance
                Redressal portal after signing in.
              </CardDescription>
              <Button asChild size="sm" variant="outline">
                <Link to="/grievances">Open Grievances</Link>
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <HelpCircle className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">Motor Insurance FAQs</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <CardDescription>
                Browse plain-language definitions for IDV, NCB, compulsory deductibles, and cashless
                repairs.
              </CardDescription>
              <Button asChild size="sm" variant="outline">
                <Link to="/glossary#faqs">Read FAQs &amp; Glossary</Link>
              </Button>
            </CardContent>
          </Card>
        </section>
      </main>
    </div>
  );
}
