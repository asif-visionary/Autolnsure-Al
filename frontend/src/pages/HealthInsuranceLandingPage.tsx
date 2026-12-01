import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Bot,
  Calculator,
  CheckCircle2,
  HeartPulse,
  Scale,
  ShieldCheck,
  Users,
} from "lucide-react";
import { PublicHeader } from "@/components/PublicHeader";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";
import { usePageMeta } from "@/lib/seo";

interface HealthProduct {
  id: string;
  code: string;
  name: string;
  insurer_name: string;
  product_type: string;
  min_sum_insured_paise: number;
  max_sum_insured_paise: number;
  min_entry_age: number;
  max_entry_age: number;
  copayment_percent: number;
  room_rent_limit: string;
  icu_limit: string;
  initial_waiting_days: number;
  ped_waiting_months: number;
  specific_disease_waiting_months: number;
  pre_hospitalisation_days: number;
  post_hospitalisation_days: number;
  daycare_covered: boolean;
  ambulance_limit_paise: number;
  ayush_covered: boolean;
  ncb_summary: string;
  network_hospitals_info: string;
  exclusions: string[];
  source_reference: string;
  last_verified_date: string;
  is_reference_only: boolean;
}

interface QuoteEstimateResponse {
  quote_id: string;
  is_indicative: boolean;
  disclaimer: string;
  pricing_factors: string[];
  recommendations: {
    product_id: string;
    plan_name: string;
    insurer_name: string;
    fit_score: number;
    base_premium_paise: number;
    gst_paise: number;
    total_premium_paise: number;
    relevance_reason: string;
    waiting_periods_summary: string;
    copayment_percent: number;
    major_exclusions: string[];
    limitations: string;
  }[];
}

interface TaxEstimateResponse {
  tax_regime: string;
  eligible_80d_self_family_inr: number;
  eligible_80d_parents_inr: number;
  eligible_80d_total_inr: number;
  eligible_80c_inr: number;
  notes: string[];
  disclaimer: string;
}

interface AssistantResponse {
  reply: string;
  detected_language: string;
  source_document: string;
  last_verified_date: string;
  human_handover_recommended: boolean;
  disclaimer: string;
}

const CATEGORIES = [
  {
    title: "Individual Health Insurance",
    type: "individual",
    desc: "Dedicated sum insured for one adult covering hospitalisation, daycare, and pre/post-hospitalisation.",
  },
  {
    title: "Family Floater Insurance",
    type: "family_floater",
    desc: "One shared sum insured covering self, spouse, dependent children, and eligible members.",
  },
  {
    title: "Parents Health Insurance",
    type: "parents",
    desc: "Tailored for parents with transparent waiting period, co-payment, and network hospital comparisons.",
  },
  {
    title: "Senior Citizen Insurance",
    type: "senior_citizen",
    desc: "Designed for ages 60+ with clear room-rent sub-limits, co-pay terms, and renewal conditions.",
  },
  {
    title: "Arogya Sanjeevani (Reference)",
    type: "arogya_sanjeevani",
    desc: "Standardized reference plan (₹50,000–₹10,00,000, 5% co-pay, 2% room / 5% ICU, 48m PED in reference).",
  },
  {
    title: "Super Top-Up Health Cover",
    type: "super_top_up",
    desc: "High-deductible catastrophic cover that kicks in once aggregate annual medical bills cross the deductible.",
  },
];

export function HealthInsuranceLandingPage() {
  usePageMeta({
    title: "Health Insurance — Individual, Family Floater, Parents & 80D | AutoInsure AI",
    description:
      "Explore Individual, Family Floater, Parents, Senior Citizen, and Arogya Sanjeevani health plans, estimate premiums, compare up to 3 plans, and calculate Section 80D/80C deductions.",
    canonicalPath: "/health",
  });

  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [selectedCompareIds, setSelectedCompareIds] = useState<string[]>([]);

  // Estimator state
  const [estType, setEstType] = useState("family_floater");
  const [estAge, setEstAge] = useState("34");
  const [estPincode, setEstPincode] = useState("600001");
  const [estMembers, setEstMembers] = useState("3");
  const [estSumInsured, setEstSumInsured] = useState("100000000"); // ₹10L in paise
  const [estPed, setEstPed] = useState(false);

  // Tax calculator state
  const [taxRegime, setTaxRegime] = useState<"old_regime" | "new_regime">("old_regime");
  const [selfPremium, setSelfPremium] = useState("24000");
  const [parentsPremium, setParentsPremium] = useState("32000");
  const [parentsSenior, setParentsSenior] = useState(true);
  const [invest80c, setInvest80c] = useState("150000");

  // AI assistant state
  const [aiQuery, setAiQuery] = useState("");

  const productsQuery = useQuery({
    queryKey: ["health-products", categoryFilter],
    queryFn: () =>
      apiRequest<HealthProduct[]>(
        `/health/products${categoryFilter ? `?product_type=${encodeURIComponent(categoryFilter)}` : ""}`
      ),
  });

  const estimateMutation = useMutation({
    mutationFn: () =>
      apiRequest<QuoteEstimateResponse>("/health/quotes/estimate", {
        method: "POST",
        body: JSON.stringify({
          product_type: estType,
          applicant_age: Number(estAge) || 30,
          pincode: estPincode,
          members_count: Number(estMembers) || 1,
          sum_insured_paise: Number(estSumInsured) || 50_000_000,
          policy_duration_years: 1,
          has_pre_existing_conditions: estPed,
        }),
      }),
  });

  const taxMutation = useMutation({
    mutationFn: () =>
      apiRequest<TaxEstimateResponse>("/health/tax/estimate", {
        method: "POST",
        body: JSON.stringify({
          tax_regime: taxRegime,
          self_family_senior: false,
          parents_senior: parentsSenior,
          self_family_premium_inr: Number(selfPremium) || 0,
          parents_premium_inr: Number(parentsPremium) || 0,
          preventive_checkup_inr: 5000,
          policy_duration_years: 1,
          section_80c_investments_inr: Number(invest80c) || 0,
        }),
      }),
  });

  const aiMutation = useMutation({
    mutationFn: (message: string) =>
      apiRequest<AssistantResponse>("/health/assistant/chat", {
        method: "POST",
        body: JSON.stringify({ message, language: "auto" }),
      }),
  });

  const comparedProducts = useMemo(() => {
    const all = productsQuery.data ?? [];
    if (selectedCompareIds.length > 0) {
      return all.filter((p) => selectedCompareIds.includes(p.id));
    }
    return all.slice(0, 3);
  }, [productsQuery.data, selectedCompareIds]);

  const toggleCompare = (id: string) => {
    setSelectedCompareIds((prev) =>
      prev.includes(id)
        ? prev.filter((x) => x !== id)
        : prev.length < 3
          ? [...prev, id]
          : prev
    );
  };

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />

      {/* Hero Section */}
      <section className="border-b bg-card">
        <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6">
          <div className="grid items-center gap-8 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-8">
              <Badge variant="outline">AutoInsure AI · Health Protection</Badge>
              <h1 className="text-3xl font-bold tracking-tight sm:text-5xl">
                Health Protection That Puts Your Family First
              </h1>
              <p className="max-w-2xl text-base text-muted-foreground sm:text-lg">
                Compare Individual, Family Floater, Parents, Senior Citizen, and Arogya Sanjeevani
                health plans transparently — with indicative premium estimation, Section 80D/80C tax
                clarity, and bilingual English/Tamil AI guidance.
              </p>
              <div className="flex flex-wrap gap-3 pt-1">
                <Button asChild size="lg">
                  <Link to="/health/dashboard">
                    Get Health Insurance
                    <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
                  </Link>
                </Button>
                <Button asChild variant="outline" size="lg">
                  <a href="#compare-plans">Compare Plans</a>
                </Button>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:col-span-4">
              <Card>
                <CardHeader className="pb-2">
                  <HeartPulse className="h-5 w-5 text-primary" aria-hidden="true" />
                  <CardTitle className="text-sm">Transparent Waiting Periods</CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  Clear 30-day initial, 24-month specific, and 24–48 month PED disclosures.
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <Users className="h-5 w-5 text-primary" aria-hidden="true" />
                  <CardTitle className="text-sm">Family &amp; Parents Focus</CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  Dedicated eligibility, co-payment, and room-rent breakdowns before you apply.
                </CardContent>
              </Card>
            </div>
          </div>
        </div>
      </section>

      <main className="mx-auto max-w-7xl space-y-14 px-4 py-10 sm:px-6">
        {/* Product Categories */}
        <section className="space-y-4">
          <h2 className="text-2xl font-bold tracking-tight">Health Insurance Categories</h2>
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {CATEGORIES.map((cat) => (
              <Card key={cat.type}>
                <CardHeader className="pb-2">
                  <CardTitle className="text-base">{cat.title}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3">
                  <CardDescription className="text-sm">{cat.desc}</CardDescription>
                  <Button
                    size="sm"
                    variant={categoryFilter === cat.type ? "default" : "outline"}
                    onClick={() =>
                      setCategoryFilter((prev) => (prev === cat.type ? "" : cat.type))
                    }
                  >
                    {categoryFilter === cat.type ? "Showing Category" : "Filter Plans"}
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        {/* Interactive Premium Estimator & AI Recommendations */}
        <section id="estimator" className="space-y-4">
          <Card className="border-primary/20">
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-primary">
                  <Calculator className="h-5 w-5" aria-hidden="true" />
                  <CardTitle className="text-xl">AI-Assisted Health Premium Estimator</CardTitle>
                </div>
                <Badge variant="outline">Indicative estimate — not an insurer quotation</Badge>
              </div>
              <CardDescription>
                Estimates are computed from configurable reference product rules and separate 18% GST.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
                <div className="space-y-1.5">
                  <Label htmlFor="h-type">Category</Label>
                  <select
                    id="h-type"
                    value={estType}
                    onChange={(e) => setEstType(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  >
                    <option value="individual">Individual</option>
                    <option value="family_floater">Family Floater</option>
                    <option value="parents">Parents</option>
                    <option value="senior_citizen">Senior Citizen</option>
                    <option value="arogya_sanjeevani">Arogya Sanjeevani</option>
                    <option value="super_top_up">Super Top-Up</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="h-age">Eldest Applicant Age</Label>
                  <Input
                    id="h-age"
                    type="number"
                    min={18}
                    max={95}
                    value={estAge}
                    onChange={(e) => setEstAge(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="h-pin">PIN Code</Label>
                  <Input
                    id="h-pin"
                    maxLength={6}
                    value={estPincode}
                    onChange={(e) => setEstPincode(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="h-members">Members</Label>
                  <Input
                    id="h-members"
                    type="number"
                    min={1}
                    max={8}
                    value={estMembers}
                    onChange={(e) => setEstMembers(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="h-si">Sum Insured</Label>
                  <select
                    id="h-si"
                    value={estSumInsured}
                    onChange={(e) => setEstSumInsured(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  >
                    <option value="50000000">₹5,00,000</option>
                    <option value="100000000">₹10,00,000</option>
                    <option value="250000000">₹25,00,000</option>
                    <option value="500000000">₹50,00,000</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-4">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={estPed}
                    onChange={(e) => setEstPed(e.target.checked)}
                  />
                  <span>Pre-existing medical conditions present</span>
                </label>
                <Button onClick={() => estimateMutation.mutate()} disabled={estimateMutation.isPending}>
                  {estimateMutation.isPending ? "Calculating..." : "Calculate Indicative Estimate"}
                </Button>
              </div>

              {estimateMutation.data && (
                <div className="space-y-3 pt-2">
                  <Alert variant="info">
                    <AlertTitle>{estimateMutation.data.disclaimer}</AlertTitle>
                    <AlertDescription className="text-xs">
                      Factors: {estimateMutation.data.pricing_factors.join(" · ")}
                    </AlertDescription>
                  </Alert>
                  <div className="grid gap-4 md:grid-cols-2">
                    {estimateMutation.data.recommendations.map((rec) => (
                      <Card key={rec.product_id}>
                        <CardHeader className="pb-2">
                          <div className="flex items-center justify-between gap-2">
                            <CardTitle className="text-base">{rec.plan_name}</CardTitle>
                            <Badge variant="secondary">Fit {rec.fit_score}/100</Badge>
                          </div>
                          <CardDescription className="text-xs">{rec.relevance_reason}</CardDescription>
                        </CardHeader>
                        <CardContent className="space-y-1.5 text-xs">
                          <p className="text-base font-bold text-primary">
                            {formatPaiseINR(rec.total_premium_paise)}/yr (incl. GST{" "}
                            {formatPaiseINR(rec.gst_paise)})
                          </p>
                          <p>
                            <strong>Waiting:</strong> {rec.waiting_periods_summary} ·{" "}
                            <strong>Co-pay:</strong> {rec.copayment_percent}%
                          </p>
                          <p className="text-muted-foreground">{rec.limitations}</p>
                        </CardContent>
                      </Card>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </section>

        {/* Side-by-Side Comparison Engine */}
        <section id="compare-plans" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Scale className="h-5 w-5 text-primary" aria-hidden="true" />
              <h2 className="text-2xl font-bold tracking-tight">
                Health Plan Comparison Engine (Select up to 3)
              </h2>
            </div>
            <Badge variant="outline">Reference Catalogue</Badge>
          </div>

          <div className="flex flex-wrap gap-2">
            {(productsQuery.data ?? []).map((p) => (
              <Button
                key={p.id}
                size="sm"
                variant={selectedCompareIds.includes(p.id) ? "default" : "outline"}
                onClick={() => toggleCompare(p.id)}
              >
                {p.name}
              </Button>
            ))}
          </div>

          <div className="overflow-x-auto rounded-xl border bg-card">
            <table className="w-full min-w-[680px] border-collapse text-left text-xs">
              <thead className="border-b bg-muted/50">
                <tr>
                  <th className="px-4 py-3 font-semibold">Parameter</th>
                  {comparedProducts.map((p) => (
                    <th key={p.id} className="px-4 py-3 font-semibold">
                      {p.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                <tr>
                  <td className="px-4 py-2.5 font-medium">Sum Insured Range</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="px-4 py-2.5">
                      {formatPaiseINR(p.min_sum_insured_paise)} – {formatPaiseINR(p.max_sum_insured_paise)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium">Co-payment</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="px-4 py-2.5">{p.copayment_percent}%</td>
                  ))}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium">Room Rent &amp; ICU</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="px-4 py-2.5">{p.room_rent_limit} / {p.icu_limit}</td>
                  ))}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium">Waiting Periods (Initial / Specific / PED)</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="px-4 py-2.5">
                      {p.initial_waiting_days}d / {p.specific_disease_waiting_months}m / {p.ped_waiting_months}m
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium">Pre / Post Hospitalisation</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="px-4 py-2.5">
                      {p.pre_hospitalisation_days}d / {p.post_hospitalisation_days}d
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-4 py-2.5 font-medium">Daycare / AYUSH / NCB</td>
                  {comparedProducts.map((p) => (
                    <td key={p.id} className="px-4 py-2.5">
                      {p.daycare_covered ? "Daycare" : "No"} · {p.ayush_covered ? "AYUSH" : "No"} · {p.ncb_summary}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        {/* Section 80D & 80C Tax Calculator */}
        <section id="tax-calculator" className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-xl">Section 80D &amp; 80C Tax Deduction Estimator</CardTitle>
              <CardDescription>
                Informational estimate only — Section 80D/80C deductions generally apply only under
                the Old Tax Regime.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-1.5">
                  <Label htmlFor="tax-regime">Tax Regime</Label>
                  <select
                    id="tax-regime"
                    value={taxRegime}
                    onChange={(e) => setTaxRegime(e.target.value as "old_regime" | "new_regime")}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  >
                    <option value="old_regime">Old Tax Regime</option>
                    <option value="new_regime">New Tax Regime</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tax-self">Self / Family Premium (₹)</Label>
                  <Input
                    id="tax-self"
                    type="number"
                    value={selfPremium}
                    onChange={(e) => setSelfPremium(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tax-parents">Parents Premium (₹)</Label>
                  <Input
                    id="tax-parents"
                    type="number"
                    value={parentsPremium}
                    onChange={(e) => setParentsPremium(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tax-80c">Section 80C Investments (₹)</Label>
                  <Input
                    id="tax-80c"
                    type="number"
                    value={invest80c}
                    onChange={(e) => setInvest80c(e.target.value)}
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={parentsSenior}
                    onChange={(e) => setParentsSenior(e.target.checked)}
                  />
                  <span>Parents are Senior Citizens (60+ yrs)</span>
                </label>
                <Button onClick={() => taxMutation.mutate()} disabled={taxMutation.isPending}>
                  Estimate Tax Deduction
                </Button>
              </div>
              {taxMutation.data && (
                <div className="rounded-lg border bg-muted/40 p-4 text-sm space-y-1.5">
                  <p className="font-semibold">
                    Eligible 80D Deduction: ₹{taxMutation.data.eligible_80d_total_inr.toLocaleString("en-IN")}{" "}
                    (Self: ₹{taxMutation.data.eligible_80d_self_family_inr.toLocaleString("en-IN")} + Parents: ₹
                    {taxMutation.data.eligible_80d_parents_inr.toLocaleString("en-IN")})
                  </p>
                  <p className="font-semibold">
                    Eligible 80C Deduction: ₹{taxMutation.data.eligible_80c_inr.toLocaleString("en-IN")}
                  </p>
                  <p className="text-xs text-muted-foreground">{taxMutation.data.disclaimer}</p>
                </div>
              )}
            </CardContent>
          </Card>
        </section>

        {/* InsureMate Health Assistant (EN / TA) */}
        <section id="health-ai" className="space-y-4">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2 text-primary">
                <Bot className="h-5 w-5" aria-hidden="true" />
                <CardTitle className="text-xl">InsureMate Health Assistant (English &amp; தமிழ்)</CardTitle>
              </div>
              <CardDescription>
                Ask about Arogya Sanjeevani, waiting periods, cashless claims, or Section 80D.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap gap-2">
                <Input
                  aria-label="Ask InsureMate Health Assistant"
                  placeholder="e.g., Section 80D la evlo tax deduction claim pannalam?"
                  value={aiQuery}
                  onChange={(e) => setAiQuery(e.target.value)}
                  className="flex-1 min-w-[220px]"
                />
                <Button
                  disabled={!aiQuery.trim() || aiMutation.isPending}
                  onClick={() => aiMutation.mutate(aiQuery)}
                >
                  Ask InsureMate
                </Button>
              </div>
              {aiMutation.data && (
                <Alert variant={aiMutation.data.human_handover_recommended ? "warning" : "info"}>
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <AlertTitle>
                    {aiMutation.data.source_document} (Verified {aiMutation.data.last_verified_date})
                  </AlertTitle>
                  <AlertDescription className="space-y-1 text-sm">
                    <p>{aiMutation.data.reply}</p>
                    <p className="text-xs text-muted-foreground">{aiMutation.data.disclaimer}</p>
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>
        </section>

        <section className="rounded-xl border bg-primary p-6 text-primary-foreground">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <h2 className="text-xl font-bold">Ready to Manage Health Policies &amp; Claims?</h2>
              <p className="text-sm text-primary-foreground/90">
                Sign in to submit health applications, track claims, and upload hospital bills for
                OCR verification.
              </p>
            </div>
            <Button asChild variant="secondary">
              <Link to="/health/dashboard">
                <ShieldCheck className="mr-2 h-4 w-4" aria-hidden="true" />
                Open Health Dashboard
              </Link>
            </Button>
          </div>
        </section>
      </main>
    </div>
  );
}
