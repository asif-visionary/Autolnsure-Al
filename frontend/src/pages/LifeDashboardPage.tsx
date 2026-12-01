import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, PlusCircle, ShieldCheck, Umbrella, Users } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import { formatPaiseINR } from "@/lib/formatters";

interface LifeProduct {
  id: string;
  name: string;
  product_category: string;
}

interface LifeNominee {
  id: string;
  policy_id: string;
  full_name: string;
  relationship: string;
  date_of_birth: string;
  share_percent: number;
  appointee_name: string | null;
}

interface LifePolicy {
  id: string;
  policy_reference: string;
  insurer_name: string;
  plan_name: string;
  life_assured_name: string;
  sum_assured_paise: number;
  policy_term_years: number;
  total_premium_paise: number;
  payment_frequency: string;
  policy_status: string;
  is_demonstration: boolean;
  nominees: LifeNominee[];
  next_due_date: string | null;
}

interface LifeClaim {
  id: string;
  policy_id: string;
  claim_reference: string;
  life_assured_name: string;
  date_of_death: string;
  claimant_name: string;
  claimant_relationship: string;
  claim_status: string;
  documents: { id: string; original_filename: string; ocr_status: string }[];
}

export function LifeDashboardPage() {
  const { session } = useAuth();
  const queryClient = useQueryClient();
  const [banner, setBanner] = useState<string | null>(null);

  // Multi-step Life Application form state
  const [productId, setProductId] = useState("");
  const [applicantName, setApplicantName] = useState("");
  const [applicantAge, setApplicantAge] = useState("32");
  const [tobaccoUser, setTobaccoUser] = useState(false);
  const [occupation, setOccupation] = useState("Software Engineer");
  const [annualIncomeInr, setAnnualIncomeInr] = useState("1500000");
  const [sumAssuredInr, setSumAssuredInr] = useState("10000000");
  const [policyTermYears, setPolicyTermYears] = useState("25");
  const [medicalDisclosures, setMedicalDisclosures] = useState("");
  const [consentAccepted, setConsentAccepted] = useState(false);

  // Nominee state
  const [nomineeName, setNomineeName] = useState("");
  const [nomineeRelationship, setNomineeRelationship] = useState("Spouse");
  const [nomineeDob, setNomineeDob] = useState("1995-06-15");

  // Death Claim state
  const [claimPolicyId, setClaimPolicyId] = useState("");
  const [lifeAssuredName, setLifeAssuredName] = useState("");
  const [dateOfDeath, setDateOfDeath] = useState("");
  const [claimantName, setClaimantName] = useState("");
  const [claimantRelationship, setClaimantRelationship] = useState("Spouse");
  const [causeOfDeath, setCauseOfDeath] = useState("");

  const productsQuery = useQuery({
    queryKey: ["life-products"],
    queryFn: () => apiRequest<LifeProduct[]>("/life/products"),
  });

  const policiesQuery = useQuery({
    queryKey: ["life-policies"],
    queryFn: () => apiRequest<LifePolicy[]>("/life/policies"),
    enabled: Boolean(session),
  });

  const claimsQuery = useQuery({
    queryKey: ["life-claims"],
    queryFn: () => apiRequest<LifeClaim[]>("/life/claims"),
    enabled: Boolean(session),
  });

  const applyMutation = useMutation({
    mutationFn: () => {
      const selectedId = productId || productsQuery.data?.[0]?.id;
      return apiRequest<LifePolicy>("/life/applications", {
        method: "POST",
        headers: {
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: JSON.stringify({
          product_id: selectedId,
          applicant_name: applicantName,
          applicant_age: Number(applicantAge) || 30,
          tobacco_user: tobaccoUser,
          occupation,
          annual_income_paise: (Number(annualIncomeInr) || 1000000) * 100,
          sum_assured_paise: (Number(sumAssuredInr) || 10000000) * 100,
          policy_term_years: Number(policyTermYears) || 25,
          payment_frequency: "annual",
          selected_riders: ["ADB"],
          medical_disclosures: medicalDisclosures || "No pre-existing conditions declared.",
          consent_accepted: consentAccepted,
          nominee: {
            full_name: nomineeName,
            relationship: nomineeRelationship,
            date_of_birth: nomineeDob,
            share_percent: 100,
          },
        }),
      });
    },
    onSuccess: (policy) => {
      setBanner(
        `Demonstration life policy ${policy.policy_reference} created with nominee registered (Demo Issued — not a live insurer policy).`,
      );
      setApplicantName("");
      setNomineeName("");
      setConsentAccepted(false);
      void queryClient.invalidateQueries({ queryKey: ["life-policies"] });
    },
  });

  const claimMutation = useMutation({
    mutationFn: () =>
      apiRequest<LifeClaim>("/life/claims", {
        method: "POST",
        body: JSON.stringify({
          policy_id: claimPolicyId || policiesQuery.data?.[0]?.id,
          life_assured_name: lifeAssuredName,
          date_of_death: dateOfDeath,
          cause_of_death: causeOfDeath || null,
          claimant_name: claimantName,
          claimant_relationship: claimantRelationship,
        }),
      }),
    onSuccess: (claim) => {
      setBanner(
        `Life claim ${claim.claim_reference} submitted for human claims officer verification.`,
      );
      setLifeAssuredName("");
      setClaimantName("");
      void queryClient.invalidateQueries({ queryKey: ["life-claims"] });
    },
  });

  const policies = policiesQuery.data ?? [];
  const claims = claimsQuery.data ?? [];
  const totalCoverPaise = policies.reduce((acc, p) => acc + p.sum_assured_paise, 0);

  return (
    <AppShell title="Life Insurance Dashboard">
      <div className="space-y-6">
        {banner && (
          <Alert>
            <ShieldCheck className="h-4 w-4" />
            <AlertDescription>{banner}</AlertDescription>
          </Alert>
        )}

        {/* Summary Cards */}
        <div className="grid gap-4 sm:grid-cols-3">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Active / Demo Life Policies</CardDescription>
              <CardTitle className="text-2xl">{policies.length}</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Total Sum Assured</CardDescription>
              <CardTitle className="text-2xl">{formatPaiseINR(totalCoverPaise)}</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Submitted Claims</CardDescription>
              <CardTitle className="text-2xl">{claims.length}</CardTitle>
            </CardHeader>
          </Card>
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          {/* Life Insurance Application Form */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg">
                <PlusCircle className="h-5 w-5 text-primary" />
                New Life Insurance Application
              </CardTitle>
              <CardDescription>
                Generates a clearly marked <code>demo_issued</code> policy record with nominee
                registration.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div>
                <Label htmlFor="life-plan">Select Life Plan</Label>
                <select
                  id="life-plan"
                  className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={productId}
                  onChange={(e) => setProductId(e.target.value)}
                >
                  {(productsQuery.data ?? []).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.product_category})
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <Label htmlFor="life-name">Applicant Full Name</Label>
                  <Input
                    id="life-name"
                    placeholder="Arun Kumar"
                    value={applicantName}
                    onChange={(e) => setApplicantName(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="life-age">Age</Label>
                  <Input
                    id="life-age"
                    type="number"
                    value={applicantAge}
                    onChange={(e) => setApplicantAge(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="life-occ">Occupation</Label>
                  <Input
                    id="life-occ"
                    value={occupation}
                    onChange={(e) => setOccupation(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="life-inc">Annual Income (INR)</Label>
                  <Input
                    id="life-inc"
                    type="number"
                    value={annualIncomeInr}
                    onChange={(e) => setAnnualIncomeInr(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="life-sa">Sum Assured (INR)</Label>
                  <Input
                    id="life-sa"
                    type="number"
                    value={sumAssuredInr}
                    onChange={(e) => setSumAssuredInr(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="life-term">Policy Term (Years)</Label>
                  <Input
                    id="life-term"
                    type="number"
                    value={policyTermYears}
                    onChange={(e) => setPolicyTermYears(e.target.value)}
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="life-med">Health &amp; Lifestyle Disclosures</Label>
                <Input
                  id="life-med"
                  placeholder="Optional medical or hazardous hobby notes"
                  value={medicalDisclosures}
                  onChange={(e) => setMedicalDisclosures(e.target.value)}
                />
              </div>

              <div className="grid gap-3 border-t pt-3 sm:grid-cols-3">
                <div>
                  <Label htmlFor="nom-name">Nominee Name</Label>
                  <Input
                    id="nom-name"
                    placeholder="Priya Arun"
                    value={nomineeName}
                    onChange={(e) => setNomineeName(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="nom-rel">Relationship</Label>
                  <Input
                    id="nom-rel"
                    value={nomineeRelationship}
                    onChange={(e) => setNomineeRelationship(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="nom-dob">Nominee DOB</Label>
                  <Input
                    id="nom-dob"
                    type="date"
                    value={nomineeDob}
                    onChange={(e) => setNomineeDob(e.target.value)}
                  />
                </div>
              </div>

              <label className="flex items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={tobaccoUser}
                  onChange={(e) => setTobaccoUser(e.target.checked)}
                />
                Tobacco / Nicotine User
              </label>

              <label className="flex items-start gap-2 text-xs text-muted-foreground">
                <input
                  type="checkbox"
                  checked={consentAccepted}
                  onChange={(e) => setConsentAccepted(e.target.checked)}
                />
                I confirm all medical, income, and lifestyle disclosures are accurate and understand
                this issues a demonstration policy record.
              </label>

              <Button
                className="w-full"
                disabled={
                  !applicantName.trim() ||
                  !nomineeName.trim() ||
                  !consentAccepted ||
                  applyMutation.isPending
                }
                onClick={() => applyMutation.mutate()}
              >
                {applyMutation.isPending ? "Submitting..." : "Submit Life Application"}
              </Button>
            </CardContent>
          </Card>

          {/* Death Claim Initiation */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg">
                <FileText className="h-5 w-5 text-primary" />
                Submit Life Death Claim
              </CardTitle>
              <CardDescription>
                Reviewed strictly by human claims officers. AI never auto-approves or settles
                claims.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div>
                <Label htmlFor="claim-policy">Select Policy</Label>
                <select
                  id="claim-policy"
                  className="mt-1 w-full rounded-md border bg-background px-3 py-2 text-sm"
                  value={claimPolicyId}
                  onChange={(e) => setClaimPolicyId(e.target.value)}
                >
                  {policies.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.policy_reference} — {p.plan_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <Label htmlFor="claim-la">Life Assured Name</Label>
                  <Input
                    id="claim-la"
                    value={lifeAssuredName}
                    onChange={(e) => setLifeAssuredName(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="claim-dod">Date of Death</Label>
                  <Input
                    id="claim-dod"
                    type="date"
                    value={dateOfDeath}
                    onChange={(e) => setDateOfDeath(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="claim-claimant">Claimant / Nominee Name</Label>
                  <Input
                    id="claim-claimant"
                    value={claimantName}
                    onChange={(e) => setClaimantName(e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="claim-rel">Relationship</Label>
                  <Input
                    id="claim-rel"
                    value={claimantRelationship}
                    onChange={(e) => setClaimantRelationship(e.target.value)}
                  />
                </div>
              </div>
              <div>
                <Label htmlFor="claim-cause">Cause of Death (Optional)</Label>
                <Input
                  id="claim-cause"
                  value={causeOfDeath}
                  onChange={(e) => setCauseOfDeath(e.target.value)}
                />
              </div>
              <Button
                className="w-full"
                variant="secondary"
                disabled={
                  policies.length === 0 ||
                  !lifeAssuredName.trim() ||
                  !dateOfDeath ||
                  !claimantName.trim() ||
                  claimMutation.isPending
                }
                onClick={() => claimMutation.mutate()}
              >
                {claimMutation.isPending ? "Submitting Claim..." : "Submit Claim Intimation"}
              </Button>
            </CardContent>
          </Card>
        </div>

        {/* Policies & Nominees */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Umbrella className="h-5 w-5 text-primary" />
              My Life Insurance Policies &amp; Nominees
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {policies.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                No life policies yet. Submit the application form above to create a demonstration
                policy.
              </p>
            ) : (
              policies.map((p) => (
                <div
                  key={p.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold">{p.plan_name}</span>
                      <Badge variant="outline">{p.policy_reference}</Badge>
                      <Badge variant="secondary">{p.policy_status}</Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      Life Assured: {p.life_assured_name} • Cover:{" "}
                      {formatPaiseINR(p.sum_assured_paise)} • Term: {p.policy_term_years} yrs •
                      Annual Total: {formatPaiseINR(p.total_premium_paise)}
                    </p>
                    {p.nominees.length > 0 && (
                      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                        <Users className="h-3.5 w-3.5" />
                        Nominees:{" "}
                        {p.nominees
                          .map((n) => `${n.full_name} (${n.relationship}, ${n.share_percent}%)`)
                          .join(", ")}
                      </p>
                    )}
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Claims Tracking */}
        {claims.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Submitted Life Claims</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {claims.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between rounded-md border p-3 text-sm"
                >
                  <div>
                    <span className="font-medium">{c.claim_reference}</span> — {c.life_assured_name}{" "}
                    (Claimant: {c.claimant_name})
                  </div>
                  <Badge variant="outline">{c.claim_status}</Badge>
                </div>
              ))}
            </CardContent>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
