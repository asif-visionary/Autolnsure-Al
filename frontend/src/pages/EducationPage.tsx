import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { BookOpen, CheckCircle2, Scale, Search, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest } from "@/lib/api";
import type {
  AccidentGuidanceStep,
  GlossaryEntry,
  PolicyComparisonResponse,
} from "@/types/phase9";

interface CustomerPolicySummary {
  id: string;
  policy_number: string;
  insurer_name: string;
  policy_type: string;
  status: string;
}

export function EducationPage() {
  const [search, setSearch] = useState("");
  const [lang, setLang] = useState<"en" | "ta">("en");
  const [selectedPolicies, setSelectedPolicies] = useState<string[]>([]);

  const glossaryQuery = useQuery({
    queryKey: ["phase9-glossary", search],
    queryFn: () =>
      apiRequest<GlossaryEntry[]>(
        `/education/glossary${search.trim() ? `?q=${encodeURIComponent(search.trim())}` : ""}`
      ),
  });

  const guidanceQuery = useQuery({
    queryKey: ["phase9-accident-guidance"],
    queryFn: () => apiRequest<AccidentGuidanceStep[]>("/education/accident-guidance"),
  });

  const policiesQuery = useQuery({
    queryKey: ["phase9-my-policies-for-compare"],
    queryFn: () => apiRequest<{ items: CustomerPolicySummary[] }>("/customer/policies"),
  });

  const compareMutation = useMutation({
    mutationFn: (policyIds: string[]) =>
      apiRequest<PolicyComparisonResponse>("/customer/education/policy-compare", {
        method: "POST",
        body: JSON.stringify({ policy_ids: policyIds }),
      }),
  });

  const togglePolicy = (id: string) => {
    setSelectedPolicies((prev) =>
      prev.includes(id)
        ? prev.filter((item) => item !== id)
        : prev.length < 3
          ? [...prev, id]
          : prev
    );
  };

  return (
    <AppShell title="Insurance Education & Policy Compare">
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <p className="text-sm text-muted-foreground">
            Plain-language motor insurance glossary, accident safety checklist, and verified policy comparison.
          </p>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant={lang === "en" ? "default" : "outline"}
              onClick={() => setLang("en")}
            >
              English
            </Button>
            <Button
              size="sm"
              variant={lang === "ta" ? "default" : "outline"}
              onClick={() => setLang("ta")}
            >
              தமிழ் (Tamil)
            </Button>
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BookOpen className="h-5 w-5" />
              Motor Insurance Glossary
            </CardTitle>
            <CardDescription>
              Search terms like IDV, Zero Depreciation, NCB, Deductible, or Bima Bharosa.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="relative max-w-md">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                className="pl-9"
                placeholder="Search insurance terms..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              {glossaryQuery.data?.map((entry) => (
                <div key={entry.slug} className="rounded-lg border p-4 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <h4 className="font-semibold">
                      {lang === "ta" ? entry.term_ta : entry.term}
                    </h4>
                    <Badge variant="outline">{entry.category}</Badge>
                  </div>
                  <p className="text-sm">
                    {lang === "ta" ? entry.plain_tamil_summary : entry.plain_english_summary}
                  </p>
                  <p className="text-xs text-muted-foreground">Example: {entry.example}</p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldAlert className="h-5 w-5" />
              Accident Safety & Claim Readiness Checklist
            </CardTitle>
            <CardDescription>
              Educational safety steps — always prioritize emergency medical care first.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-3">
            {guidanceQuery.data?.map((step) => (
              <div key={step.step_number} className="rounded-lg border p-4 space-y-2">
                <Badge>Step {step.step_number}</Badge>
                <h4 className="font-semibold">
                  {lang === "ta" ? step.title_ta : step.title}
                </h4>
                <ul className="space-y-1.5 text-sm">
                  {(lang === "ta" ? step.checklist_ta : step.checklist).map((line, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
                      <span>{line}</span>
                    </li>
                  ))}
                </ul>
                <p className="text-xs text-muted-foreground border-t pt-2">{step.safety_note}</p>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Scale className="h-5 w-5" />
              Compare Your Policies
            </CardTitle>
            <CardDescription>
              Select 2 or 3 of your own policies to compare verified IDV, premium, deductible, NCB, and add-ons.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap gap-3">
              {(policiesQuery.data?.items ?? []).map((p) => (
                <div key={p.id} className="flex items-center gap-2 rounded-md border px-3 py-2">
                  <Checkbox
                    id={`cmp-${p.id}`}
                    checked={selectedPolicies.includes(p.id)}
                    onCheckedChange={() => togglePolicy(p.id)}
                  />
                  <Label htmlFor={`cmp-${p.id}`} className="text-sm">
                    {p.policy_number} ({p.insurer_name})
                  </Label>
                </div>
              ))}
              {(policiesQuery.data?.items.length ?? 0) < 2 && (
                <p className="text-sm text-muted-foreground">
                  Add or link at least 2 policies to use side-by-side comparison.
                </p>
              )}
            </div>
            <Button
              disabled={selectedPolicies.length < 2 || compareMutation.isPending}
              onClick={() => compareMutation.mutate(selectedPolicies)}
            >
              Compare Selected ({selectedPolicies.length})
            </Button>

            {compareMutation.data && (
              <div className="space-y-3">
                <div className="grid gap-4 md:grid-cols-3">
                  {compareMutation.data.items.map((item) => (
                    <div key={item.policy_id} className="rounded-lg border p-4 space-y-1.5 text-sm">
                      <div className="font-semibold">{item.policy_number}</div>
                      <div className="text-xs text-muted-foreground">
                        {item.insurer_name} • {item.policy_type}
                      </div>
                      <div>IDV: ₹{(item.idv_paise / 100).toLocaleString("en-IN")}</div>
                      <div>Premium: ₹{(item.premium_paise / 100).toLocaleString("en-IN")}</div>
                      <div>
                        NCB: {item.ncb_percent !== null ? `${item.ncb_percent}%` : "Not specified"}
                      </div>
                      <div className="text-xs text-muted-foreground">
                        Add-ons: {item.add_ons.length > 0 ? item.add_ons.join(", ") : "None listed"}
                      </div>
                    </div>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">{compareMutation.data.disclaimer}</p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
