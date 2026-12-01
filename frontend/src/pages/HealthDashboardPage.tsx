import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, HeartPulse, PlusCircle, RefreshCw, ShieldCheck } from "lucide-react";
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

interface HealthProduct {
  id: string;
  name: string;
  product_type: string;
}

interface HealthPolicy {
  id: string;
  policy_reference: string;
  product_type: string;
  insurer_name: string;
  plan_name: string;
  sum_insured_paise: number;
  total_premium_paise: number;
  policy_status: string;
  is_demonstration: boolean;
  members: { full_name: string; relationship: string; age: number }[];
  expiry_date: string | null;
}

interface HealthClaim {
  id: string;
  policy_id: string;
  claim_reference: string;
  insured_member_name: string;
  claim_type: string;
  hospital_name: string;
  admission_date: string;
  claimed_amount_paise: number;
  claim_status: string;
  documents: { id: string; original_filename: string; ocr_status: string }[];
}

export function HealthDashboardPage() {
  const { session } = useAuth();
  const queryClient = useQueryClient();
  const [banner, setBanner] = useState<string | null>(null);

  // Application form state
  const [productId, setProductId] = useState("");
  const [memberName, setMemberName] = useState("");
  const [memberAge, setMemberAge] = useState("32");
  const [pincode, setPincode] = useState("600001");
  const [sumInsured] = useState("50000000");
  const [medicalConsent, setMedicalConsent] = useState(false);

  // Claim form state
  const [claimPolicyId, setClaimPolicyId] = useState("");
  const [hospitalName, setHospitalName] = useState("");
  const [claimAmountInr, setClaimAmountInr] = useState("45000");

  const productsQuery = useQuery({
    queryKey: ["health-products-all"],
    queryFn: () => apiRequest<HealthProduct[]>("/health/products"),
  });

  const policiesQuery = useQuery({
    queryKey: ["my-health-policies"],
    queryFn: () => apiRequest<HealthPolicy[]>("/health/policies"),
    enabled: Boolean(session),
  });

  const claimsQuery = useQuery({
    queryKey: ["my-health-claims"],
    queryFn: () => apiRequest<HealthClaim[]>("/health/claims"),
    enabled: Boolean(session),
  });

  const applyMutation = useMutation({
    mutationFn: () =>
      apiRequest<HealthPolicy>("/health/policies/apply", {
        method: "POST",
        headers: { "Idempotency-Key": `hlth-${Date.now()}` },
        body: JSON.stringify({
          product_id: productId || productsQuery.data?.[0]?.id,
          pincode,
          sum_insured_paise: Number(sumInsured),
          policy_duration_years: 1,
          medical_disclosure_consent: medicalConsent,
          members: [
            {
              full_name: memberName.trim() || "Policyholder",
              relationship: "self",
              age: Number(memberAge) || 32,
            },
          ],
        }),
      }),
    onSuccess: (created) => {
      setBanner(
        `Demonstration health policy ${created.policy_reference} recorded (${created.policy_status}).`
      );
      void queryClient.invalidateQueries({ queryKey: ["my-health-policies"] });
    },
    onError: (err: Error) => setBanner(err.message),
  });

  const renewMutation = useMutation({
    mutationFn: (id: string) =>
      apiRequest<HealthPolicy>(`/health/policies/${id}/renew`, { method: "POST" }),
    onSuccess: (updated) => {
      setBanner(`Renewal request recorded for ${updated.policy_reference}.`);
      void queryClient.invalidateQueries({ queryKey: ["my-health-policies"] });
    },
  });

  const claimMutation = useMutation({
    mutationFn: () =>
      apiRequest<HealthClaim>("/health/claims", {
        method: "POST",
        body: JSON.stringify({
          policy_id: claimPolicyId || policiesQuery.data?.[0]?.id,
          insured_member_name: memberName.trim() || "Policyholder",
          claim_type: "reimbursement",
          hospital_name: hospitalName.trim() || "Network Hospital",
          hospital_location: "Chennai",
          admission_date: "2026-11-25",
          treatment_category: "Hospitalisation",
          claimed_amount_paise: Math.max(100, (Number(claimAmountInr) || 1000) * 100),
        }),
      }),
    onSuccess: (created) => {
      setBanner(`Health claim ${created.claim_reference} submitted (${created.claim_status}).`);
      void queryClient.invalidateQueries({ queryKey: ["my-health-claims"] });
    },
    onError: (err: Error) => setBanner(err.message),
  });

  const policies = policiesQuery.data ?? [];
  const claims = claimsQuery.data ?? [];
  const totalSumInsured = policies.reduce((acc, p) => acc + p.sum_insured_paise, 0);

  return (
    <AppShell title="Health Insurance Dashboard">
      <div className="space-y-6">
        {banner && (
          <Alert>
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            <AlertDescription>{banner}</AlertDescription>
          </Alert>
        )}

        {/* Summary Widgets */}
        <div className="grid gap-4 sm:grid-cols-3">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Health Policies</CardDescription>
              <CardTitle className="text-2xl">{policies.length}</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Total Sum Insured</CardDescription>
              <CardTitle className="text-2xl">{formatPaiseINR(totalSumInsured)}</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Health Claims</CardDescription>
              <CardTitle className="text-2xl">{claims.length}</CardTitle>
            </CardHeader>
          </Card>
        </div>

        {/* Apply for Health Policy */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2 text-primary">
              <PlusCircle className="h-5 w-5" aria-hidden="true" />
              <CardTitle className="text-lg">Apply for Health Insurance (Demonstration Workflow)</CardTitle>
            </div>
            <CardDescription>
              Explicit medical disclosure consent is required. Policies created here are marked as
              demonstration records until verified insurer issuance.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="space-y-1.5">
                <Label htmlFor="app-prod">Health Plan</Label>
                <select
                  id="app-prod"
                  value={productId || productsQuery.data?.[0]?.id || ""}
                  onChange={(e) => setProductId(e.target.value)}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                >
                  {(productsQuery.data ?? []).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="app-name">Insured Member Name</Label>
                <Input
                  id="app-name"
                  placeholder="Karthik Subramanian"
                  value={memberName}
                  onChange={(e) => setMemberName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="app-age">Age</Label>
                <Input
                  id="app-age"
                  type="number"
                  value={memberAge}
                  onChange={(e) => setMemberAge(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="app-pin">PIN Code</Label>
                <Input
                  id="app-pin"
                  maxLength={6}
                  value={pincode}
                  onChange={(e) => setPincode(e.target.value)}
                />
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={medicalConsent}
                  onChange={(e) => setMedicalConsent(e.target.checked)}
                />
                <span>I consent to medical disclosure processing under DPDP guidelines.</span>
              </label>
              <Button
                disabled={applyMutation.isPending || !medicalConsent}
                onClick={() => applyMutation.mutate()}
              >
                Submit Demonstration Application
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* My Health Policies */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <HeartPulse className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">My Health Policies</CardTitle>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {policiesQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading health policies...</p>
            ) : !policies.length ? (
              <p className="text-sm text-muted-foreground">No health policies recorded yet.</p>
            ) : (
              policies.map((pol) => (
                <div key={pol.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold">{pol.plan_name}</span>
                      <Badge variant="outline">{pol.policy_reference}</Badge>
                      <Badge variant="secondary">{pol.policy_status}</Badge>
                      {pol.is_demonstration && <Badge variant="outline">Demo Record</Badge>}
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Sum Insured: {formatPaiseINR(pol.sum_insured_paise)} · Premium:{" "}
                      {formatPaiseINR(pol.total_premium_paise)} · Members: {pol.members.length}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={renewMutation.isPending}
                    onClick={() => renewMutation.mutate(pol.id)}
                  >
                    <RefreshCw className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
                    Request Renewal
                  </Button>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Submit & Track Health Claims */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-primary" aria-hidden="true" />
              <CardTitle className="text-lg">My Health Claims</CardTitle>
            </div>
            <CardDescription>
              Submit cashless/reimbursement claims; final claim decisions are made only by
              authorized insurer personnel.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {policies.length > 0 && (
              <div className="grid gap-3 rounded-lg border bg-muted/30 p-4 sm:grid-cols-3">
                <select
                  aria-label="Select health policy for claim"
                  value={claimPolicyId || policies[0]?.id || ""}
                  onChange={(e) => setClaimPolicyId(e.target.value)}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                >
                  {policies.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.policy_reference} ({p.plan_name})
                    </option>
                  ))}
                </select>
                <Input
                  placeholder="Hospital Name"
                  value={hospitalName}
                  onChange={(e) => setHospitalName(e.target.value)}
                />
                <div className="flex gap-2">
                  <Input
                    type="number"
                    placeholder="Amount (₹)"
                    value={claimAmountInr}
                    onChange={(e) => setClaimAmountInr(e.target.value)}
                  />
                  <Button disabled={claimMutation.isPending} onClick={() => claimMutation.mutate()}>
                    Submit Claim
                  </Button>
                </div>
              </div>
            )}

            {claimsQuery.isLoading ? (
              <p className="text-sm text-muted-foreground">Loading health claims...</p>
            ) : !claims.length ? (
              <p className="text-sm text-muted-foreground">No health claims submitted yet.</p>
            ) : (
              claims.map((clm) => (
                <div key={clm.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold">{clm.claim_reference}</span>
                      <Badge variant="outline">{clm.claim_type}</Badge>
                      <Badge variant="secondary">{clm.claim_status}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {clm.hospital_name} · Admitted {clm.admission_date} ·{" "}
                      {formatPaiseINR(clm.claimed_amount_paise)}
                    </p>
                  </div>
                  <Badge variant="outline">{clm.documents.length} document(s)</Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
