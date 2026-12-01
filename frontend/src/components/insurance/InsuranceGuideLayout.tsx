import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileText,
  Scale,
  Search,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { PublicHeader } from "@/components/PublicHeader";
import {
  InsuranceCalculator,
  type CalculatorMode,
} from "@/components/insurance/InsuranceCalculator";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { REGULATORY_DISCLAIMER, REGULATORY_FACTS } from "@/data/insuranceRegulatory";
import { usePageMeta } from "@/lib/seo";

export interface GuideBreadcrumb {
  label: string;
  to: string;
}

export interface GuideSection {
  id: string;
  title: string;
  paragraphs: string[];
  bullets?: string[];
}

export interface GuideFeature {
  title: string;
  description: string;
  condition: string;
}

export interface GuideAddon {
  name: string;
  purpose: string;
  coverage: string;
  limitations: string;
  premiumImpact: string;
}

export interface GuideComparison {
  title: string;
  headers: string[];
  rows: string[][];
}

export interface GuideClaimStep {
  step: number;
  title: string;
  detail: string;
}

export interface GuideDocumentGroup {
  category: string;
  items: string[];
}

export interface GuideTerm {
  term: string;
  meaning: string;
}

export interface GuideFaq {
  category: string;
  question: string;
  answer: string;
}

export interface GuideRelatedLink {
  title: string;
  description: string;
  to: string;
}

export interface InsuranceGuideData {
  vehicleKind: "car" | "bike";
  canonicalPath: string;
  seoTitle: string;
  seoDescription: string;
  breadcrumbs: GuideBreadcrumb[];
  badge: string;
  title: string;
  subtitle: string;
  calculatorMode: CalculatorMode;
  calculatorTitle: string;
  overviewSections: GuideSection[];
  features: GuideFeature[];
  coveredItems: string[];
  excludedItems: string[];
  addons?: GuideAddon[];
  comparison: GuideComparison;
  premiumSections: GuideSection[];
  regulatoryFactIds: string[];
  claimSteps: GuideClaimStep[];
  documentGroups: GuideDocumentGroup[];
  terminology: GuideTerm[];
  faqs: GuideFaq[];
  relatedLinks: GuideRelatedLink[];
}

const JUMP_LINKS = [
  { id: "overview", label: "Overview" },
  { id: "features", label: "Features" },
  { id: "coverage", label: "Coverage" },
  { id: "exclusions", label: "Exclusions" },
  { id: "addons", label: "Add-ons" },
  { id: "comparison", label: "Comparison" },
  { id: "premium", label: "Premium" },
  { id: "claims", label: "Claims" },
  { id: "documents", label: "Documents" },
  { id: "faqs", label: "FAQs" },
];

function VehicleIllustration({ kind }: { kind: "car" | "bike" }) {
  return (
    <svg
      viewBox="0 0 320 140"
      className="h-36 w-full max-w-xs text-primary"
      role="img"
      aria-label={kind === "car" ? "Car insurance illustration" : "Two-wheeler insurance illustration"}
    >
      <rect x="8" y="8" width="304" height="124" rx="16" fill="currentColor" fillOpacity="0.06" />
      {kind === "car" ? (
        <g stroke="currentColor" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round">
          <path d="M55 92h210M75 92l18-34h108l24 22 20 12" />
          <circle cx="102" cy="96" r="14" fill="white" />
          <circle cx="218" cy="96" r="14" fill="white" />
          <path d="M110 58v20M165 58v20" />
        </g>
      ) : (
        <g stroke="currentColor" strokeWidth="3" fill="none" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="96" cy="92" r="20" fill="white" />
          <circle cx="224" cy="92" r="20" fill="white" />
          <path d="M96 92l42-34h46l24 34M138 58l-10-16h24M184 58l14-14h18" />
        </g>
      )}
    </svg>
  );
}

export function InsuranceGuideLayout({ data }: { data: InsuranceGuideData }) {
  const [faqSearch, setFaqSearch] = useState("");
  const [openFaqIndex, setOpenFaqIndex] = useState<number | null>(0);

  const visibleJumpLinks = useMemo(
    () => JUMP_LINKS.filter((item) => item.id !== "addons" || Boolean(data.addons?.length)),
    [data.addons]
  );

  const filteredFaqs = useMemo(() => {
    const q = faqSearch.trim().toLowerCase();
    if (!q) return data.faqs;
    return data.faqs.filter(
      (f) =>
        f.question.toLowerCase().includes(q) ||
        f.answer.toLowerCase().includes(q) ||
        f.category.toLowerCase().includes(q)
    );
  }, [data.faqs, faqSearch]);

  const relevantFacts = useMemo(
    () => REGULATORY_FACTS.filter((f) => data.regulatoryFactIds.includes(f.id)),
    [data.regulatoryFactIds]
  );

  const jsonLd = useMemo(
    () => [
      {
        "@context": "https://schema.org",
        "@type": "Article",
        headline: data.title,
        description: data.seoDescription,
        author: { "@type": "Organization", name: "AutoInsure AI" },
      },
      {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        itemListElement: data.breadcrumbs.map((b, idx) => ({
          "@type": "ListItem",
          position: idx + 1,
          name: b.label,
          item: `https://autolnsure-al.vercel.app${b.to}`,
        })),
      },
      {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        mainEntity: data.faqs.map((f) => ({
          "@type": "Question",
          name: f.question,
          acceptedAnswer: { "@type": "Answer", text: f.answer },
        })),
      },
    ],
    [data]
  );

  usePageMeta({
    title: data.seoTitle,
    description: data.seoDescription,
    canonicalPath: data.canonicalPath,
    jsonLd,
  });

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />

      {/* Hero Section */}
      <section className="border-b bg-card">
        <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:py-10">
          <nav aria-label="Breadcrumb" className="mb-4 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
            {data.breadcrumbs.map((crumb, index) => (
              <span key={crumb.to} className="inline-flex items-center gap-1.5">
                {index > 0 && <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />}
                {index === data.breadcrumbs.length - 1 ? (
                  <span className="font-medium text-foreground">{crumb.label}</span>
                ) : (
                  <Link to={crumb.to} className="hover:text-primary hover:underline">
                    {crumb.label}
                  </Link>
                )}
              </span>
            ))}
          </nav>

          <div className="grid items-center gap-8 lg:grid-cols-12">
            <div className="space-y-4 lg:col-span-8">
              <Badge variant="outline">{data.badge}</Badge>
              <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{data.title}</h1>
              <p className="max-w-3xl text-base leading-relaxed text-muted-foreground">
                {data.subtitle}
              </p>
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Button asChild>
                  <Link to="/register">
                    Explore Portal &amp; Link Policy
                    <ArrowRight className="ml-2 h-4 w-4" aria-hidden="true" />
                  </Link>
                </Button>
                <Button asChild variant="outline">
                  <a href="#calculator">Calculate Illustrative Premium</a>
                </Button>
              </div>
            </div>
            <div className="flex justify-center lg:col-span-4">
              <VehicleIllustration kind={data.vehicleKind} />
            </div>
          </div>
        </div>
      </section>

      {/* Sticky Jump Navigation */}
      <div className="sticky top-16 z-30 border-b bg-background/95 backdrop-blur">
        <nav
          aria-label="Section jump links"
          className="mx-auto flex max-w-7xl items-center gap-2 overflow-x-auto px-4 py-2.5 sm:px-6"
        >
          {visibleJumpLinks.map((item) => (
            <a
              key={item.id}
              href={`#${item.id}`}
              className="shrink-0 rounded-full border bg-card px-3 py-1 text-xs font-medium text-muted-foreground transition-colors hover:border-primary hover:text-primary"
            >
              {item.label}
            </a>
          ))}
        </nav>
      </div>

      <main className="mx-auto max-w-7xl space-y-14 px-4 py-10 sm:px-6">
        {/* Overview & Core Concepts */}
        <section id="overview" className="scroll-mt-32 space-y-6">
          <div className="grid gap-6 lg:grid-cols-2">
            {data.overviewSections.map((sec) => (
              <article key={sec.id} id={sec.id} className="rounded-xl border bg-card p-6 shadow-sm">
                <h2 className="text-xl font-semibold tracking-tight">{sec.title}</h2>
                <div className="mt-3 space-y-3 text-sm leading-relaxed text-muted-foreground">
                  {sec.paragraphs.map((p, idx) => (
                    <p key={idx}>{p}</p>
                  ))}
                  {sec.bullets && (
                    <ul className="list-disc space-y-1.5 pl-5">
                      {sec.bullets.map((b) => (
                        <li key={b}>{b}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </article>
            ))}
          </div>
        </section>

        {/* Key Features */}
        <section id="features" className="scroll-mt-32 space-y-4">
          <h2 className="text-2xl font-bold tracking-tight">Key Features &amp; Benefits</h2>
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {data.features.map((feat) => (
              <Card key={feat.title}>
                <CardHeader className="pb-2">
                  <div className="flex items-center gap-2 text-primary">
                    <ShieldCheck className="h-5 w-5 shrink-0" aria-hidden="true" />
                    <CardTitle className="text-base">{feat.title}</CardTitle>
                  </div>
                </CardHeader>
                <CardContent className="space-y-2 text-sm">
                  <p className="text-muted-foreground">{feat.description}</p>
                  <p className="rounded bg-muted/60 px-2.5 py-1.5 text-xs text-foreground">
                    <strong>Condition:</strong> {feat.condition}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        {/* Coverage & Exclusions */}
        <section id="coverage" className="scroll-mt-32 grid gap-6 lg:grid-cols-2">
          <Card className="border-emerald-500/30">
            <CardHeader>
              <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400">
                <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
                <CardTitle className="text-xl">What Is Covered</CardTitle>
              </div>
              <CardDescription>
                Inclusions subject to policy schedule, deductibles, and statutory compliance.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="space-y-2.5 text-sm">
                {data.coveredItems.map((item) => (
                  <li key={item} className="flex items-start gap-2.5">
                    <CheckCircle2
                      className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600"
                      aria-hidden="true"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <Card id="exclusions" className="scroll-mt-32 border-destructive/30">
            <CardHeader>
              <div className="flex items-center gap-2 text-destructive">
                <XCircle className="h-5 w-5" aria-hidden="true" />
                <CardTitle className="text-xl">What Is Not Covered (Exclusions)</CardTitle>
              </div>
              <CardDescription>
                Standard exclusions under Indian motor insurance wordings.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ul className="space-y-2.5 text-sm">
                {data.excludedItems.map((item) => (
                  <li key={item} className="flex items-start gap-2.5">
                    <XCircle
                      className="mt-0.5 h-4 w-4 shrink-0 text-destructive"
                      aria-hidden="true"
                    />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </section>

        {/* Add-on Covers */}
        {data.addons && data.addons.length > 0 && (
          <section id="addons" className="scroll-mt-32 space-y-4">
            <h2 className="text-2xl font-bold tracking-tight">Optional Add-On Covers Explained</h2>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {data.addons.map((addon) => (
                <Card key={addon.name}>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-base">{addon.name}</CardTitle>
                    <CardDescription className="text-xs">{addon.purpose}</CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-2 text-xs leading-relaxed">
                    <p>
                      <strong>Coverage:</strong> {addon.coverage}
                    </p>
                    <p className="text-muted-foreground">
                      <strong>Limitations:</strong> {addon.limitations}
                    </p>
                    <p className="text-primary">
                      <strong>Premium impact:</strong> {addon.premiumImpact}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </section>
        )}

        {/* Comparison Table */}
        <section id="comparison" className="scroll-mt-32 space-y-4">
          <div className="flex items-center gap-2">
            <Scale className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="text-2xl font-bold tracking-tight">{data.comparison.title}</h2>
          </div>
          <div className="overflow-x-auto rounded-xl border bg-card">
            <table className="w-full min-w-[600px] border-collapse text-left text-sm">
              <thead className="border-b bg-muted/50">
                <tr>
                  {data.comparison.headers.map((h) => (
                    <th key={h} className="px-4 py-3 font-semibold">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.comparison.rows.map((row, rIdx) => (
                  <tr key={rIdx} className="hover:bg-muted/30">
                    {row.map((cell, cIdx) => (
                      <td
                        key={cIdx}
                        className={`px-4 py-3 ${cIdx === 0 ? "font-medium text-foreground" : "text-muted-foreground"}`}
                      >
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Premium Factors, Regulatory Provenance & Calculator */}
        <section id="premium" className="scroll-mt-32 space-y-6">
          <h2 className="text-2xl font-bold tracking-tight">
            Premium Calculation, IDV &amp; Regulatory Reference
          </h2>

          <div className="grid gap-6 lg:grid-cols-2">
            {data.premiumSections.map((sec) => (
              <Card key={sec.id}>
                <CardHeader className="pb-2">
                  <CardTitle className="text-lg">{sec.title}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2.5 text-sm leading-relaxed text-muted-foreground">
                  {sec.paragraphs.map((p, idx) => (
                    <p key={idx}>{p}</p>
                  ))}
                  {sec.bullets && (
                    <ul className="list-disc space-y-1 pl-5">
                      {sec.bullets.map((b) => (
                        <li key={b}>{b}</li>
                      ))}
                    </ul>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>

          <Alert variant="warning">
            <ShieldAlert className="h-4 w-4" aria-hidden="true" />
            <AlertTitle>Regulatory Provenance &amp; Verification Notice</AlertTitle>
            <AlertDescription className="text-xs">{REGULATORY_DISCLAIMER}</AlertDescription>
          </Alert>

          <div className="overflow-x-auto rounded-xl border bg-card">
            <table className="w-full min-w-[680px] border-collapse text-left text-xs">
              <thead className="border-b bg-muted/50">
                <tr>
                  <th className="px-4 py-2.5 font-semibold">Statutory / Tariff Item</th>
                  <th className="px-4 py-2.5 font-semibold">Verified Reference Value</th>
                  <th className="px-4 py-2.5 font-semibold">Effective Date</th>
                  <th className="px-4 py-2.5 font-semibold">Official Source</th>
                  <th className="px-4 py-2.5 font-semibold">Last Verified</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {relevantFacts.map((fact) => (
                  <tr key={fact.id}>
                    <td className="px-4 py-2.5 font-medium">{fact.label}</td>
                    <td className="px-4 py-2.5">{fact.value}</td>
                    <td className="px-4 py-2.5 font-mono">{fact.effectiveDate}</td>
                    <td className="px-4 py-2.5">
                      <a
                        href={fact.sourceUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="text-primary underline"
                      >
                        {fact.sourceTitle}
                      </a>
                    </td>
                    <td className="px-4 py-2.5 font-mono">{fact.lastVerified}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <InsuranceCalculator mode={data.calculatorMode} title={data.calculatorTitle} />
        </section>

        {/* Claim Process Timeline & Document Checklist */}
        <section id="claims" className="scroll-mt-32 space-y-6">
          <h2 className="text-2xl font-bold tracking-tight">How Claims &amp; Repairs Work</h2>
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            {data.claimSteps.map((step) => (
              <Card key={step.step}>
                <CardHeader className="pb-2">
                  <Badge variant="outline" className="w-fit">
                    Step {step.step}
                  </Badge>
                  <CardTitle className="pt-1 text-base">{step.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-xs leading-relaxed text-muted-foreground">{step.detail}</p>
                </CardContent>
              </Card>
            ))}
          </div>

          <div id="documents" className="scroll-mt-32 grid gap-4 md:grid-cols-2">
            {data.documentGroups.map((grp) => (
              <Card key={grp.category}>
                <CardHeader className="pb-2">
                  <div className="flex items-center gap-2 text-primary">
                    <FileText className="h-4 w-4" aria-hidden="true" />
                    <CardTitle className="text-base">{grp.category}</CardTitle>
                  </div>
                </CardHeader>
                <CardContent>
                  <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted-foreground">
                    {grp.items.map((doc) => (
                      <li key={doc}>{doc}</li>
                    ))}
                  </ul>
                </CardContent>
              </Card>
            ))}
          </div>
        </section>

        {/* Terminology */}
        <section className="space-y-4">
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-primary" aria-hidden="true" />
            <h2 className="text-2xl font-bold tracking-tight">Important Insurance Terminology</h2>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {data.terminology.map((t) => (
              <div key={t.term} className="rounded-lg border bg-card p-4">
                <h3 className="text-sm font-semibold">{t.term}</h3>
                <p className="mt-1 text-xs leading-relaxed text-muted-foreground">{t.meaning}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Searchable FAQ Accordion */}
        <section id="faqs" className="scroll-mt-32 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-2xl font-bold tracking-tight">Frequently Asked Questions</h2>
            <div className="relative w-full sm:w-72">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                type="search"
                aria-label="Search FAQs"
                placeholder="Search questions..."
                value={faqSearch}
                onChange={(e) => setFaqSearch(e.target.value)}
                className="pl-9"
              />
            </div>
          </div>

          <div className="space-y-2.5">
            {filteredFaqs.map((faq, idx) => {
              const isOpen = openFaqIndex === idx;
              return (
                <div key={faq.question} className="rounded-lg border bg-card">
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    onClick={() => setOpenFaqIndex(isOpen ? null : idx)}
                    className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
                  >
                    <div>
                      <span className="mr-2 text-[11px] font-semibold uppercase tracking-wider text-primary">
                        {faq.category}
                      </span>
                      <span className="text-sm font-semibold">{faq.question}</span>
                    </div>
                    <ChevronDown
                      className={`h-4 w-4 shrink-0 transition-transform ${isOpen ? "rotate-180" : ""}`}
                      aria-hidden="true"
                    />
                  </button>
                  {isOpen && (
                    <div className="border-t px-5 py-3.5 text-sm leading-relaxed text-muted-foreground">
                      {faq.answer}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* Related Topics & Portal CTA */}
        <section className="space-y-4">
          <h2 className="text-2xl font-bold tracking-tight">Explore Related Insurance Topics</h2>
          <div className="grid gap-4 md:grid-cols-3">
            {data.relatedLinks.map((rel) => (
              <Link
                key={rel.to}
                to={rel.to}
                className="rounded-xl border bg-card p-5 transition-colors hover:border-primary"
              >
                <h3 className="font-semibold text-primary">{rel.title}</h3>
                <p className="mt-1 text-xs text-muted-foreground">{rel.description}</p>
              </Link>
            ))}
          </div>
        </section>

        <section className="rounded-xl border bg-primary p-6 text-primary-foreground sm:p-8">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1.5">
              <h2 className="text-xl font-bold">Ready to manage your vehicle &amp; policy in AutoInsure AI?</h2>
              <p className="max-w-2xl text-sm text-primary-foreground/90">
                Add your vehicle, link an existing policy, locate nearby garages, or test our claims
                and roadside workflows. AutoInsure AI is an insurance intelligence platform, not an
                authorized insurer or policy issuer.
              </p>
            </div>
            <div className="flex flex-wrap gap-2.5">
              <Button asChild variant="secondary">
                <Link to="/vehicles">Register Vehicle</Link>
              </Button>
              <Button asChild variant="outline" className="border-white/40 bg-transparent text-white hover:bg-white/10">
                <Link to="/claims/new">Start Claim Demo</Link>
              </Button>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
