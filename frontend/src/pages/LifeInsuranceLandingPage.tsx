import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Bot,
  Calculator,
  CheckCircle2,
  Scale,
  Shield,
  ShieldCheck,
  Umbrella,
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

interface LifeRiderInfo {
  code: string;
  name: string;
  description: string;
  waiting_period_days: number;
  limitations: string;
  additional_rate_bps: number;
}

interface LifeProduct {
  id: string;
  code: string;
  name: string;
  insurer_name: string;
  product_category: string;
  orientation: string;
  min_sum_assured_paise: number;
  max_sum_assured_paise: number;
  min_entry_age: number;
  max_entry_age: number;
  min_policy_term_years: number;
  max_policy_term_years: number;
  payment_modes: string[];
  death_benefit_summary: string;
  maturity_benefit_summary: string;
  return_of_premium_available: boolean;
  flexible_cover_supported: boolean;
  riders: LifeRiderInfo[];
  medical_underwriting_summary: string;
  exclusions: string[];
  grace_period_days: number;
  revival_window_years: number;
  free_look_days: number;
  base_rate_per_lakh_paise: number;
  source_reference: string;
  last_verified_date: string;
  is_reference_only: boolean;
}

interface TermPremiumResponse {
  product_name: string;
  sum_assured_paise: number;
  policy_term_years: number;
  payment_frequency: string;
  annual_base_premium_paise: number;
  rider_premium_paise: number;
  gst_paise: number;
  total_annual_premium_paise: number;
  monthly_equivalent_paise: number;
  total_outlay_over_term_paise: number;
  selected_riders: string[];
  factors: string[];
  underwriting_note: string;
  is_demonstration: boolean;
  disclaimer: string;
}

interface LifeCoverResponse {
  pv_family_needs_inr: number;
  total_liabilities_inr: number;
  future_goals_inr: number;
  existing_resources_inr: number;
  recommended_life_cover_inr: number;
  educational_benchmark_range_inr: [number, number];
  assumptions_summary: string;
  disclaimer: string;
}

interface LifeTaxResponse {
  financial_year: string;
  tax_regime: string;
  eligible_80c_life_premium_inr: number;
  eligible_80c_total_inr: number;
  section_10_10d_maturity_status: string;
  section_10_10d_death_benefit_note: string;
  conditions: string[];
  disclaimer: string;
}

interface LifeAssistantResponse {
  reply: string;
  detected_language: string;
  source_document: string;
  last_verified_date: string;
  human_handover_recommended: boolean;
  disclaimer: string;
}

const CATEGORY_LABELS: Record<string, string> = {
  term_life: "Pure Term Life",
  trop: "Term with Return of Premium",
  flexible_term: "Flexible Term Life",
  whole_life: "Whole Life Cover",
  ulip: "ULIP (Market-Linked Reference)",
  endowment: "Endowment Plan",
  money_back: "Money-Back Plan",
  child_plan: "Child Education Plan",
  pension_annuity: "Pension & Annuity",
};

const RIDER_OPTIONS = [
  { code: "ADB", label: "Accidental Death Benefit (ADB)" },
  { code: "CI", label: "Critical Illness (CI)" },
  { code: "ATPD", label: "Accidental Total & Permanent Disability (ATPD)" },
  { code: "WOP", label: "Waiver of Premium (WOP)" },
];

const LIFE_FAQS = [
  {
    q: "What is the difference between Pure Term Insurance and TROP?",
    a: "Pure Term pays the Sum Assured to nominees if the life assured passes away during the policy term and has no maturity payout, keeping premiums low. Term with Return of Premium (TROP) refunds total base premiums paid (excluding GST/rider charges) if you survive the term, at a higher annual premium.",
  },
  {
    q: "What are the Free-Look, Grace Period, and Section 45 rules in India?",
    a: "Under IRDAI rules, life policies carry a 30-day free-look period for electronic/distance purchases, a 15-day (monthly) or 30-day (annual/half-yearly) grace period for renewal premiums, a 5-year revival window for lapsed policies, and Section 45 protection against questioning after 3 consecutive policy years except for proven fraud.",
  },
  {
    q: "Are ULIP returns or life insurance tax exemptions guaranteed?",
    a: "No. ULIP returns are market-linked and carry investment risk. For taxation, Section 80C deductions apply only under the Old Tax Regime (capped at Rs 1.5 lakh), and Section 10(10D) maturity exemption depends on annual premium limits (<= 10% of Sum Assured and <= Rs 5 lakh aggregate for policies issued on or after 1 Apr 2023). Death benefits generally remain exempt under Section 10(10D).",
  },
];

export function LifeInsuranceLandingPage() {
  usePageMeta({
    title: "Life Insurance & Term Cover Calculator | AutoInsure AI",
    description:
      "Compare Indian term life, TROP, flexible term, whole life, and retirement reference plans. Calculate life cover needs, term premiums, and Section 80C/10(10D) tax impact.",
    canonicalPath: "/life",
  });

  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [selectedCompareIds, setSelectedCompareIds] = useState<string[]>([]);

  // Term Premium Calculator state
  const [premAge, setPremAge] = useState(32);
  const [premGender, setPremGender] = useState("male");
  const [premCoverInr, setPremCoverInr] = useState(10_000_000);
  const [premTermYears, setPremTermYears] = useState(25);
  const [premFrequency, setPremFrequency] = useState("annual");
  const [premTobacco, setPremTobacco] = useState(false);
  const [premRiders, setPremRiders] = useState<string[]>(["ADB"]);

  // Life Cover Requirement Calculator state
  const [annualIncomeInr, setAnnualIncomeInr] = useState(1_200_000);
  const [monthlyExpensesInr, setMonthlyExpensesInr] = useState(50_000);
  const [supportYears, setSupportYears] = useState(20);
  const [totalLiabilitiesInr, setTotalLiabilitiesInr] = useState(2_500_000);
  const [futureGoalsInr, setFutureGoalsInr] = useState(1_500_000);
  const [existingAssetsInr, setExistingAssetsInr] = useState(500_000);
  const [existingCoverInr, setExistingCoverInr] = useState(1_000_000);

  // Tax Estimator state
  const [taxRegime, setTaxRegime] = useState<"old_regime" | "new_regime">("old_regime");
  const [taxPremiumInr, setTaxPremiumInr] = useState(45_000);
  const [taxSumAssuredInr, setTaxSumAssuredInr] = useState(10_000_000);
  const [taxPolicyType, setTaxPolicyType] = useState("term_life");
  const [taxOther80cInr, setTaxOther80cInr] = useState(100_000);

  // AI Assistant state
  const [chatMsg, setChatMsg] = useState("");
  const [chatLang, setChatLang] = useState<"auto" | "en" | "ta">("auto");

  const productsQuery = useQuery({
    queryKey: ["life-products"],
    queryFn: () => apiRequest<LifeProduct[]>("/life/products"),
  });

  const filteredProducts = useMemo(() => {
    const items = productsQuery.data ?? [];
    if (categoryFilter === "all") return items;
    return items.filter((p) => p.product_category === categoryFilter);
  }, [productsQuery.data, categoryFilter]);

  const premiumMutation = useMutation({
    mutationFn: () =>
      apiRequest<TermPremiumResponse>("/life/calculator/premium", {
        method: "POST",
        body: JSON.stringify({
          product_id: productsQuery.data?.[0]?.id ?? null,
          age: premAge,
          gender: premGender,
          sum_assured_paise: premCoverInr * 100,
          policy_term_years: premTermYears,
          payment_frequency: premFrequency,
          tobacco_user: premTobacco,
          selected_riders: premRiders,
        }),
      }),
  });

  const coverMutation = useMutation({
    mutationFn: () =>
      apiRequest<LifeCoverResponse>("/life/calculator/coverage", {
        method: "POST",
        body: JSON.stringify({
          annual_income_inr: annualIncomeInr,
          monthly_household_expenses_inr: monthlyExpensesInr,
          support_years: supportYears,
          inflation_rate_percent: 6.0,
          investment_return_percent: 8.0,
          total_liabilities_inr: totalLiabilitiesInr,
          future_goals_inr: futureGoalsInr,
          existing_assets_inr: existingAssetsInr,
          existing_life_cover_inr: existingCoverInr,
        }),
      }),
  });

  const compareMutation = useMutation({
    mutationFn: (ids: string[]) =>
      apiRequest<LifeProduct[]>("/life/plans/compare", {
        method: "POST",
        body: JSON.stringify({ product_ids: ids }),
      }),
  });

  const taxMutation = useMutation({
    mutationFn: () =>
      apiRequest<LifeTaxResponse>("/life/tax/estimate", {
        method: "POST",
        body: JSON.stringify({
          financial_year: "2025-26",
          tax_regime: taxRegime,
          annual_life_premium_inr: taxPremiumInr,
          sum_assured_inr: taxSumAssuredInr,
          policy_type: taxPolicyType,
          issued_on_or_after_apr_2023: true,
          other_80c_investments_inr: taxOther80cInr,
        }),
      }),
  });

  const assistantMutation = useMutation({
    mutationFn: () =>
      apiRequest<LifeAssistantResponse>("/life/assistant/chat", {
        method: "POST",
        body: JSON.stringify({
          message: chatMsg,
          language: chatLang,
        }),
      }),
  });

  function toggleCompare(id: string) {
    setSelectedCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((item) => item !== id);
      if (prev.length >= 3) return [...prev.slice(1), id];
      return [...prev, id];
    });
  }

  function toggleRider(code: string) {
    setPremRiders((prev) =>
      prev.includes(code) ? prev.filter((item) => item !== code) : [...prev, code],
    );
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />

      {/* Hero Section */}
      <section className="border-b bg-gradient-to-b from-primary/5 via-background to-background py-14">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
            <div className="space-y-5 lg:col-span-7">
              <Badge variant="secondary" className="gap-1.5 px-3 py-1">
                <Umbrella className="h-3.5 w-3.5 text-primary" />
                Life Insurance Protection & Advisory
              </Badge>
              <h1 className="text-3xl font-bold tracking-tight sm:text-5xl">
                Protect Your Family&apos;s Financial Future
              </h1>
              <p className="max-w-2xl text-base text-muted-foreground sm:text-lg">
                Compare Pure Term, TROP, Flexible Term, Whole Life, ULIP reference, and Retirement
                plans. Estimate your family&apos;s cover requirement using present-value cashflow
                modeling, explore riders, and verify Section 80C &amp; 10(10D) tax rules.
              </p>
              <div className="flex flex-wrap gap-3">
                <Button asChild size="lg" className="gap-2">
                  <Link to="/life/dashboard">
                    Explore Life Insurance <ArrowRight className="h-4 w-4" />
                  </Link>
                </Button>
                <Button asChild size="lg" variant="outline">
                  <a href="#cover-calculator">Calculate Life Cover</a>
                </Button>
              </div>
            </div>

            <Card className="lg:col-span-5">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-lg">
                  <ShieldCheck className="h-5 w-5 text-primary" />
                  Transparent Regulatory &amp; Demo Standards
                </CardTitle>
                <CardDescription>
                  Built with IRDAI disclosures and honest demonstration boundaries.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-sm text-muted-foreground">
                <div className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  <span>
                    Indicative premiums only — final underwriting depends on insurer medical and
                    financial assessment.
                  </span>
                </div>
                <div className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  <span>
                    Market-linked ULIP references never show guaranteed return projections.
                  </span>
                </div>
                <div className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  <span>
                    Death claims include nominee tracking, OCR document hints, and human review
                    (AI never auto-approves).
                  </span>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      </section>

      <main className="mx-auto max-w-7xl space-y-14 px-4 py-12 sm:px-6 lg:px-8">
        {/* Product Catalogue & 3-Plan Comparison */}
        <section className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="text-2xl font-bold">Life Insurance Reference Plans</h2>
              <p className="text-sm text-muted-foreground">
                Filter across life insurance categories and select up to 3 plans to compare side by
                side.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Filter life plan category"
                className="rounded-md border bg-background px-3 py-2 text-sm"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
              >
                <option value="all">All Categories</option>
                {Object.entries(CATEGORY_LABELS).map(([k, label]) => (
                  <option key={k} value={k}>
                    {label}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                disabled={selectedCompareIds.length < 2 || compareMutation.isPending}
                onClick={() => compareMutation.mutate(selectedCompareIds)}
              >
                <Scale className="mr-2 h-4 w-4" />
                Compare Selected ({selectedCompareIds.length}/3)
              </Button>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {filteredProducts.map((plan) => {
              const selected = selectedCompareIds.includes(plan.id);
              return (
                <Card key={plan.id} className={selected ? "border-primary ring-1 ring-primary" : ""}>
                  <CardHeader>
                    <div className="flex items-start justify-between gap-2">
                      <Badge variant="outline">
                        {CATEGORY_LABELS[plan.product_category] ?? plan.product_category}
                      </Badge>
                      <Badge variant="secondary">Reference Only</Badge>
                    </div>
                    <CardTitle className="mt-2 text-lg">{plan.name}</CardTitle>
                    <CardDescription>{plan.insurer_name}</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3 text-sm">
                    <p className="text-muted-foreground">{plan.death_benefit_summary}</p>
                    <div className="grid grid-cols-2 gap-2 rounded-md bg-muted/50 p-2.5 text-xs">
                      <div>
                        <span className="text-muted-foreground">Cover Range</span>
                        <div className="font-medium">
                          {formatPaiseINR(plan.min_sum_assured_paise)} –{" "}
                          {formatPaiseINR(plan.max_sum_assured_paise)}
                        </div>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Entry Age / Term</span>
                        <div className="font-medium">
                          {plan.min_entry_age}–{plan.max_entry_age} yrs • up to{" "}
                          {plan.max_policy_term_years} yrs
                        </div>
                      </div>
                    </div>
                    <div className="flex items-center justify-between pt-2">
                      <Button
                        size="sm"
                        variant={selected ? "default" : "outline"}
                        onClick={() => toggleCompare(plan.id)}
                      >
                        {selected ? "Selected" : "Add to Compare"}
                      </Button>
                      <Button asChild size="sm" variant="ghost">
                        <Link to="/life/dashboard">Apply</Link>
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>

          {compareMutation.data && (
            <Card>
              <CardHeader>
                <CardTitle>Side-by-Side Life Plan Comparison</CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b">
                      <th className="py-2 pr-4 font-semibold">Feature</th>
                      {compareMutation.data.map((p) => (
                        <th key={p.id} className="py-2 pr-4 font-semibold">
                          {p.name}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    <tr>
                      <td className="py-2 pr-4 font-medium">Category</td>
                      {compareMutation.data.map((p) => (
                        <td key={p.id} className="py-2 pr-4">
                          {CATEGORY_LABELS[p.product_category] ?? p.product_category}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-medium">Maturity Benefit</td>
                      {compareMutation.data.map((p) => (
                        <td key={p.id} className="py-2 pr-4 text-muted-foreground">
                          {p.maturity_benefit_summary}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-medium">TROP / Flexible</td>
                      {compareMutation.data.map((p) => (
                        <td key={p.id} className="py-2 pr-4">
                          {p.return_of_premium_available ? "ROP Yes" : "Pure Term"} /{" "}
                          {p.flexible_cover_supported ? "Flexible" : "Fixed"}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-2 pr-4 font-medium">Grace / Free-Look</td>
                      {compareMutation.data.map((p) => (
                        <td key={p.id} className="py-2 pr-4">
                          {p.grace_period_days}d grace • {p.free_look_days}d free-look
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </section>

        {/* Calculators Grid */}
        <section id="cover-calculator" className="grid gap-6 lg:grid-cols-2">
          {/* Term Premium Calculator */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Calculator className="h-5 w-5 text-primary" />
                Term Insurance Premium Calculator
              </CardTitle>
              <CardDescription>
                Indicative mortality &amp; rider estimate with GST breakdown.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <Label htmlFor="prem-age">Age (Years)</Label>
                  <Input
                    id="prem-age"
                    type="number"
                    min={18}
                    max={75}
                    value={premAge}
                    onChange={(e) => setPremAge(Number(e.target.value) || 18)}
                  />
                </div>
                <div>
                  <Label htmlFor="prem-gender">Gender</Label>
                  <select
                    id="prem-gender"
                    className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                    value={premGender}
                    onChange={(e) => setPremGender(e.target.value)}
                  >
                    <option value="male">Male</option>
                    <option value="female">Female</option>
                    <option value="unspecified">Prefer not to say</option>
                  </select>
                </div>
                <div>
                  <Label htmlFor="prem-cover">Sum Assured (INR)</Label>
                  <Input
                    id="prem-cover"
                    type="number"
                    min={500000}
                    step={500000}
                    value={premCoverInr}
                    onChange={(e) => setPremCoverInr(Number(e.target.value) || 500000)}
                  />
                </div>
                <div>
                  <Label htmlFor="prem-term">Policy Term (Years)</Label>
                  <Input
                    id="prem-term"
                    type="number"
                    min={5}
                    max={45}
                    value={premTermYears}
                    onChange={(e) => setPremTermYears(Number(e.target.value) || 5)}
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-4">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={premTobacco}
                    onChange={(e) => setPremTobacco(e.target.checked)}
                  />
                  Tobacco / Nicotine User
                </label>
                <select
                  aria-label="Payment frequency"
                  className="rounded-md border bg-background px-3 py-1.5 text-sm"
                  value={premFrequency}
                  onChange={(e) => setPremFrequency(e.target.value)}
                >
                  <option value="annual">Annual</option>
                  <option value="semi_annual">Semi-Annual</option>
                  <option value="quarterly">Quarterly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <Label>Optional Riders</Label>
                <div className="grid gap-2 sm:grid-cols-2">
                  {RIDER_OPTIONS.map((r) => (
                    <label key={r.code} className="flex items-center gap-2 text-xs">
                      <input
                        type="checkbox"
                        checked={premRiders.includes(r.code)}
                        onChange={() => toggleRider(r.code)}
                      />
                      {r.label}
                    </label>
                  ))}
                </div>
              </div>

              <Button
                className="w-full"
                disabled={premiumMutation.isPending}
                onClick={() => premiumMutation.mutate()}
              >
                {premiumMutation.isPending ? "Calculating..." : "Calculate Term Premium"}
              </Button>

              {premiumMutation.data && (
                <Alert>
                  <Shield className="h-4 w-4" />
                  <AlertTitle>
                    Estimated Annual Total:{" "}
                    {formatPaiseINR(premiumMutation.data.total_annual_premium_paise)}
                  </AlertTitle>
                  <AlertDescription className="space-y-1 text-xs">
                    <div>
                      Base: {formatPaiseINR(premiumMutation.data.annual_base_premium_paise)} •
                      Riders: {formatPaiseINR(premiumMutation.data.rider_premium_paise)} • GST:{" "}
                      {formatPaiseINR(premiumMutation.data.gst_paise)}
                    </div>
                    <div>
                      Monthly Equivalent:{" "}
                      {formatPaiseINR(premiumMutation.data.monthly_equivalent_paise)}
                    </div>
                    <p className="text-muted-foreground">{premiumMutation.data.disclaimer}</p>
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>

          {/* Life Cover Requirement Calculator */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Umbrella className="h-5 w-5 text-primary" />
                Life Cover Requirement Calculator (PV Model)
              </CardTitle>
              <CardDescription>
                Calculates inflation-adjusted family income replacement plus liabilities and goals.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <Label htmlFor="cov-income">Annual Income (INR)</Label>
                  <Input
                    id="cov-income"
                    type="number"
                    value={annualIncomeInr}
                    onChange={(e) => setAnnualIncomeInr(Number(e.target.value) || 0)}
                  />
                </div>
                <div>
                  <Label htmlFor="cov-exp">Monthly Expenses (INR)</Label>
                  <Input
                    id="cov-exp"
                    type="number"
                    value={monthlyExpensesInr}
                    onChange={(e) => setMonthlyExpensesInr(Number(e.target.value) || 0)}
                  />
                </div>
                <div>
                  <Label htmlFor="cov-years">Support Horizon (Years)</Label>
                  <Input
                    id="cov-years"
                    type="number"
                    min={1}
                    max={50}
                    value={supportYears}
                    onChange={(e) => setSupportYears(Number(e.target.value) || 1)}
                  />
                </div>
                <div>
                  <Label htmlFor="cov-liab">Total Liabilities / Loans (INR)</Label>
                  <Input
                    id="cov-liab"
                    type="number"
                    value={totalLiabilitiesInr}
                    onChange={(e) => setTotalLiabilitiesInr(Number(e.target.value) || 0)}
                  />
                </div>
                <div>
                  <Label htmlFor="cov-goals">Future Milestones / Education (INR)</Label>
                  <Input
                    id="cov-goals"
                    type="number"
                    value={futureGoalsInr}
                    onChange={(e) => setFutureGoalsInr(Number(e.target.value) || 0)}
                  />
                </div>
                <div>
                  <Label htmlFor="cov-assets">Existing Assets + Cover (INR)</Label>
                  <Input
                    id="cov-assets"
                    type="number"
                    value={existingAssetsInr + existingCoverInr}
                    onChange={(e) => {
                      setExistingAssetsInr(Number(e.target.value) || 0);
                      setExistingCoverInr(0);
                    }}
                  />
                </div>
              </div>

              <Button
                className="w-full"
                variant="secondary"
                disabled={coverMutation.isPending}
                onClick={() => coverMutation.mutate()}
              >
                {coverMutation.isPending ? "Calculating..." : "Calculate Recommended Cover"}
              </Button>

              {coverMutation.data && (
                <Alert>
                  <AlertTitle>
                    Recommended Cover: Rs{" "}
                    {coverMutation.data.recommended_life_cover_inr.toLocaleString("en-IN")}
                  </AlertTitle>
                  <AlertDescription className="space-y-1 text-xs">
                    <div>
                      PV of Family Needs: Rs{" "}
                      {coverMutation.data.pv_family_needs_inr.toLocaleString("en-IN")} •
                      Educational Benchmark: Rs{" "}
                      {coverMutation.data.educational_benchmark_range_inr[0].toLocaleString(
                        "en-IN",
                      )}{" "}
                      – Rs{" "}
                      {coverMutation.data.educational_benchmark_range_inr[1].toLocaleString(
                        "en-IN",
                      )}
                    </div>
                    <p className="text-muted-foreground">{coverMutation.data.disclaimer}</p>
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>
        </section>

        {/* Section 80C & 10(10D) Tax Estimator + InsureMate Life Assistant */}
        <section className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Section 80C &amp; Section 10(10D) Tax Estimator</CardTitle>
              <CardDescription>
                Verify Old vs New Regime eligibility and 10% Sum Assured / Rs 5L maturity rules.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <Label htmlFor="tax-regime">Tax Regime</Label>
                  <select
                    id="tax-regime"
                    className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                    value={taxRegime}
                    onChange={(e) => setTaxRegime(e.target.value as "old_regime" | "new_regime")}
                  >
                    <option value="old_regime">Old Tax Regime (80C Eligible)</option>
                    <option value="new_regime">New Tax Regime (No 80C)</option>
                  </select>
                </div>
                <div>
                  <Label htmlFor="tax-type">Policy Type</Label>
                  <select
                    id="tax-type"
                    className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                    value={taxPolicyType}
                    onChange={(e) => setTaxPolicyType(e.target.value)}
                  >
                    <option value="term_life">Pure Term Life</option>
                    <option value="trop">Term with Return of Premium</option>
                    <option value="endowment">Endowment</option>
                    <option value="ulip">ULIP</option>
                  </select>
                </div>
                <div>
                  <Label htmlFor="tax-prem">Annual Life Premium (INR)</Label>
                  <Input
                    id="tax-prem"
                    type="number"
                    value={taxPremiumInr}
                    onChange={(e) => setTaxPremiumInr(Number(e.target.value) || 0)}
                  />
                </div>
                <div>
                  <Label htmlFor="tax-sa">Sum Assured (INR)</Label>
                  <Input
                    id="tax-sa"
                    type="number"
                    value={taxSumAssuredInr}
                    onChange={(e) => setTaxSumAssuredInr(Number(e.target.value) || 1)}
                  />
                </div>
                <div className="sm:col-span-2">
                  <Label htmlFor="tax-other">Other 80C Investments (PPF/ELSS/EPF INR)</Label>
                  <Input
                    id="tax-other"
                    type="number"
                    value={taxOther80cInr}
                    onChange={(e) => setTaxOther80cInr(Number(e.target.value) || 0)}
                  />
                </div>
              </div>
              <Button
                className="w-full"
                disabled={taxMutation.isPending}
                onClick={() => taxMutation.mutate()}
              >
                Estimate 80C &amp; 10(10D) Impact
              </Button>
              {taxMutation.data && (
                <Alert>
                  <AlertTitle>
                    Eligible 80C Life Deduction: Rs{" "}
                    {taxMutation.data.eligible_80c_life_premium_inr.toLocaleString("en-IN")} (Total
                    80C: Rs {taxMutation.data.eligible_80c_total_inr.toLocaleString("en-IN")})
                  </AlertTitle>
                  <AlertDescription className="space-y-1 text-xs">
                    <div>{taxMutation.data.section_10_10d_maturity_status}</div>
                    <div>{taxMutation.data.section_10_10d_death_benefit_note}</div>
                    <p className="text-muted-foreground">{taxMutation.data.disclaimer}</p>
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>

          {/* InsureMate Life Assistant */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Bot className="h-5 w-5 text-primary" />
                InsureMate Life Assistant (English &amp; Tamil)
              </CardTitle>
              <CardDescription>
                Grounded answers on term cover, riders, Section 45, 80C, 10(10D), and death claims.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex gap-2">
                <select
                  aria-label="Assistant language"
                  className="rounded-md border bg-background px-3 py-2 text-sm"
                  value={chatLang}
                  onChange={(e) => setChatLang(e.target.value as "auto" | "en" | "ta")}
                >
                  <option value="auto">Auto Detect</option>
                  <option value="en">English</option>
                  <option value="ta">Tamil / Tanglish</option>
                </select>
                <Input
                  placeholder="Ask about term cover, riders, Section 80C, or claims..."
                  value={chatMsg}
                  onChange={(e) => setChatMsg(e.target.value)}
                />
                <Button
                  disabled={chatMsg.trim().length < 2 || assistantMutation.isPending}
                  onClick={() => assistantMutation.mutate()}
                >
                  Ask
                </Button>
              </div>
              {assistantMutation.data && (
                <Alert>
                  <AlertTitle>
                    InsureMate ({assistantMutation.data.detected_language.toUpperCase()})
                  </AlertTitle>
                  <AlertDescription className="space-y-1.5 text-sm">
                    <p>{assistantMutation.data.reply}</p>
                    <p className="text-xs text-muted-foreground">
                      Source: {assistantMutation.data.source_document} (Verified{" "}
                      {assistantMutation.data.last_verified_date})
                    </p>
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>
        </section>

        {/* FAQs */}
        <section className="space-y-4">
          <h2 className="text-2xl font-bold">Life Insurance FAQs</h2>
          <div className="grid gap-4 md:grid-cols-3">
            {LIFE_FAQS.map((item) => (
              <Card key={item.q}>
                <CardHeader>
                  <CardTitle className="text-base">{item.q}</CardTitle>
                </CardHeader>
                <CardContent className="text-sm text-muted-foreground">{item.a}</CardContent>
              </Card>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
