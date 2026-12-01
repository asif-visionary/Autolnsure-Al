import { Link, Navigate } from "react-router-dom";
import { ArrowRight, Bot, Car, ClipboardCheck, MapPin, ShieldCheck, Truck } from "lucide-react";
import { PublicHeader } from "@/components/PublicHeader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/contexts/AuthContext";
import { getRoleDashboardPath } from "@/lib/roles";
import { usePageMeta } from "@/lib/seo";

export function PublicHomePage() {
  const { session, authContext, isLoading } = useAuth();

  usePageMeta({
    title: "AutoInsure AI — Motor Insurance, Claims Intelligence & Roadside Assistance",
    description:
      "Transparent car and bike insurance portal for Indian vehicle owners. Manage policies, track claims with human-supervised AI assistance, locate garages, and pay premiums securely.",
    canonicalPath: "/",
  });

  if (!isLoading && session && authContext) {
    return <Navigate to={getRoleDashboardPath(authContext.role)} replace />;
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />

      <main className="mx-auto max-w-7xl space-y-16 px-4 py-12 sm:px-6">
        <section className="grid items-center gap-8 lg:grid-cols-12">
          <div className="space-y-5 lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs font-medium text-primary">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              <span>Automobile Insurance Intelligence Platform</span>
            </div>
            <h1 className="text-3xl font-bold tracking-tight sm:text-5xl">
              Transparent motor insurance, claims tracking, and AI-assisted guidance.
            </h1>
            <p className="max-w-2xl text-base text-muted-foreground sm:text-lg">
              Manage your private car and two-wheeler policies, submit and track motor claims,
              discover verified repair garages, and request roadside assistance from one secure
              platform.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Button asChild size="lg">
                <Link to="/register">
                  Create Free Account
                  <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
                </Link>
              </Button>
              <Button asChild variant="outline" size="lg">
                <Link to="/knowledge-hub">Explore Knowledge Hub</Link>
              </Button>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:col-span-5">
            <Card>
              <CardHeader className="pb-2">
                <Car className="h-5 w-5 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Car &amp; Bike Policies</CardTitle>
              </CardHeader>
              <CardContent>
                <CardDescription>
                  Compare comprehensive, third-party, own-damage, and zero-depreciation coverage.
                </CardDescription>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <ClipboardCheck className="h-5 w-5 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Supervised Claims</CardTitle>
              </CardHeader>
              <CardContent>
                <CardDescription>
                  AI-assisted damage estimates with human claims officers retaining final authority.
                </CardDescription>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <MapPin className="h-5 w-5 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Garage &amp; OSRM Routing</CardTitle>
              </CardHeader>
              <CardContent>
                <CardDescription>
                  Locate nearby repair workshops using real OpenStreetMap and OSRM route timing.
                </CardDescription>
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <Truck className="h-5 w-5 text-primary" aria-hidden="true" />
                <CardTitle className="text-base">Roadside Assistance</CardTitle>
              </CardHeader>
              <CardContent>
                <CardDescription>
                  Request towing, battery jumpstart, or minor roadside repair for your vehicles.
                </CardDescription>
              </CardContent>
            </Card>
          </div>
        </section>

        <section className="grid gap-6 rounded-xl border bg-card p-6 md:grid-cols-3">
          <div className="space-y-2">
            <Bot className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="text-lg font-semibold">Four-Layer Agentic Architecture</h2>
            <p className="text-sm text-muted-foreground">
              Built around Perception, Decision, Action, and Learning with strict human-in-the-loop
              oversight.
            </p>
            <Link to="/why-autoinsure" className="inline-block text-sm font-medium text-primary hover:underline">
              Why AutoInsure AI? →
            </Link>
          </div>
          <div className="space-y-2">
            <ShieldCheck className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="text-lg font-semibold">Enterprise Intelligence</h2>
            <p className="text-sm text-muted-foreground">
              Role-scoped portals for Claims Officers, Fraud Investigators, Finance Managers, and
              Administrators.
            </p>
            <Link to="/enterprise" className="inline-block text-sm font-medium text-primary hover:underline">
              Explore Enterprise Solutions →
            </Link>
          </div>
          <div className="space-y-2">
            <ClipboardCheck className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="text-lg font-semibold">Help &amp; Policyholder Support</h2>
            <p className="text-sm text-muted-foreground">
              Read FAQs, motor glossary definitions, claims guidance, and contact channels.
            </p>
            <Link to="/support-center" className="inline-block text-sm font-medium text-primary hover:underline">
              Visit Help Center →
            </Link>
          </div>
        </section>
      </main>
    </div>
  );
}
