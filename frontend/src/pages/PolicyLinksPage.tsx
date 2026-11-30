import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Clock, FileCheck2, ShieldAlert } from "lucide-react";
import { z } from "zod";
import { AppShell } from "@/components/AppShell";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import { policyLinkSchema } from "@/lib/validators";

type PolicyLinkForm = z.infer<typeof policyLinkSchema>;

interface PolicyLinkItem {
  id: string;
  provider: string;
  policy_number_masked: string;
  vehicle_registration_normalized: string;
  verification_status: string;
  attempt_count: number;
  requested_at: string;
  verified_at: string | null;
  failure_category: string | null;
  provider_summary_json: {
    is_sandbox_fixture?: boolean;
    policy_status?: string | null;
    provider_message?: string;
  } | null;
  message: string | null;
}

interface PolicyLinkList {
  items: PolicyLinkItem[];
  total_items: number;
}

const STATUS_BADGE: Record<
  string,
  { label: string; variant: "success" | "warning" | "destructive" | "info" | "outline" }
> = {
  verified: { label: "Verified", variant: "success" },
  pending_verification: { label: "Pending Verification", variant: "info" },
  provider_unavailable: { label: "Insurer Integration Pending", variant: "warning" },
  manual_review_required: { label: "Additional Verification Needed", variant: "warning" },
  rejected: { label: "Not Matched / Rejected", variant: "destructive" },
  conflict: { label: "Unable to Link", variant: "destructive" },
};

export function PolicyLinksPage() {
  const queryClient = useQueryClient();
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitNotice, setSubmitNotice] = useState<string | null>(null);
  const [challengeCodes, setChallengeCodes] = useState<Record<string, string>>({});
  const [verifyingId, setVerifyingId] = useState<string | null>(null);

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["policy-links"],
    queryFn: () => apiRequest<PolicyLinkList>("/customer/policy-links"),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<PolicyLinkForm>({
    resolver: zodResolver(policyLinkSchema),
    defaultValues: {
      provider: "",
      policyNumber: "",
      vehicleRegistrationNumber: "",
      holderDob: "",
    },
  });

  const onSubmit = async (values: PolicyLinkForm) => {
    setSubmitError(null);
    setSubmitNotice(null);
    try {
      const created = await apiRequest<PolicyLinkItem>("/customer/policy-links", {
        method: "POST",
        body: JSON.stringify({
          provider: values.provider,
          policy_number: values.policyNumber,
          vehicle_registration_number: values.vehicleRegistrationNumber,
          holder_dob: values.holderDob || undefined,
        }),
      });
      setSubmitNotice(
        created.message || "Policy link request submitted. Check status below."
      );
      reset();
      await queryClient.invalidateQueries({ queryKey: ["policy-links"] });
    } catch (err) {
      setSubmitError(
        err instanceof ApiClientError ? err.message : "Could not submit policy link request."
      );
    }
  };

  const handleChallengeSubmit = async (requestId: string) => {
    const code = (challengeCodes[requestId] || "").trim();
    if (!code) return;
    setVerifyingId(requestId);
    setSubmitError(null);
    try {
      await apiRequest<PolicyLinkItem>(`/customer/policy-links/${requestId}/verification`, {
        method: "POST",
        body: JSON.stringify({ verification_code: code }),
      });
      await queryClient.invalidateQueries({ queryKey: ["policy-links"] });
    } catch (err) {
      setSubmitError(err instanceof ApiClientError ? err.message : "Verification failed.");
    } finally {
      setVerifyingId(null);
    }
  };

  return (
    <AppShell title="Link Existing Insurance Policy">
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Request Form */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileCheck2 className="h-5 w-5 text-primary" aria-hidden="true" />
              Policy Ownership Verification
            </CardTitle>
            <CardDescription>
              Policies are only marked verified when confirmed by an authorized insurer source.
              Public vehicle lookup APIs alone do not verify policy ownership.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {submitError && (
              <Alert variant="destructive">
                <AlertDescription>{submitError}</AlertDescription>
              </Alert>
            )}
            {submitNotice && (
              <Alert variant="info">
                <AlertDescription>{submitNotice}</AlertDescription>
              </Alert>
            )}

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <Label htmlFor="provider">Insurer / Provider name</Label>
                <Input
                  id="provider"
                  placeholder="e.g. ICICI Lombard, HDFC Ergo"
                  aria-invalid={Boolean(errors.provider)}
                  {...register("provider")}
                />
                {errors.provider && (
                  <p className="text-xs text-destructive">{errors.provider.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="policyNumber">Policy number</Label>
                <Input
                  id="policyNumber"
                  placeholder="Enter exact policy number"
                  className="font-mono"
                  aria-invalid={Boolean(errors.policyNumber)}
                  {...register("policyNumber")}
                />
                {errors.policyNumber && (
                  <p className="text-xs text-destructive">{errors.policyNumber.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="regNumber">Vehicle registration number</Label>
                <Input
                  id="regNumber"
                  placeholder="TN09AB1234"
                  className="font-mono uppercase"
                  aria-invalid={Boolean(errors.vehicleRegistrationNumber)}
                  {...register("vehicleRegistrationNumber")}
                />
                {errors.vehicleRegistrationNumber && (
                  <p className="text-xs text-destructive">
                    {errors.vehicleRegistrationNumber.message}
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="holderDob">Policyholder DOB (if required by insurer)</Label>
                <Input id="holderDob" type="date" {...register("holderDob")} />
              </div>

              <Button type="submit" className="w-full" isLoading={isSubmitting}>
                Submit verification request
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Requests List */}
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Your Policy Link Requests</CardTitle>
            <CardDescription>
              Track verification outcomes, additional checks, or support review status.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {isLoading && (
              <p className="text-sm text-muted-foreground">Loading policy link requests...</p>
            )}
            {isError && (
              <Alert variant="destructive">
                <AlertDescription className="flex items-center justify-between gap-2">
                  <span>Could not load your policy link requests.</span>
                  <Button size="sm" variant="outline" onClick={() => refetch()}>
                    Retry
                  </Button>
                </AlertDescription>
              </Alert>
            )}
            {data && data.items.length === 0 && (
              <div className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">
                No policy link requests submitted yet. Submit your policy details on the left to
                begin verification.
              </div>
            )}
            {data?.items.map((item) => {
              const badge = STATUS_BADGE[item.verification_status] ?? {
                label: item.verification_status,
                variant: "outline" as const,
              };
              return (
                <div key={item.id} className="rounded-lg border p-4 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold">{item.provider}</p>
                      <p className="font-mono text-xs text-muted-foreground">
                        Policy {item.policy_number_masked} • Vehicle{" "}
                        {item.vehicle_registration_normalized}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant={badge.variant}>{badge.label}</Badge>
                      {item.provider_summary_json?.is_sandbox_fixture && (
                        <Badge variant="outline">Dev Sandbox Fixture</Badge>
                      )}
                    </div>
                  </div>

                  {item.message && (
                    <p className="text-xs text-muted-foreground flex items-start gap-1.5">
                      {item.verification_status === "verified" ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                      ) : item.verification_status === "provider_unavailable" ? (
                        <Clock className="h-4 w-4 text-amber-600 shrink-0" />
                      ) : (
                        <AlertCircle className="h-4 w-4 text-muted-foreground shrink-0" />
                      )}
                      <span>{item.message}</span>
                    </p>
                  )}

                  {item.verification_status === "provider_unavailable" && (
                    <Alert variant="warning">
                      <AlertTitle>Insurer integration pending</AlertTitle>
                      <AlertDescription className="text-xs">
                        Live automated verification with this insurer is not enabled yet. Contact
                        support if you need manual policy schedule verification.
                      </AlertDescription>
                    </Alert>
                  )}

                  {item.verification_status === "manual_review_required" && (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <Input
                        placeholder="Enter insurer verification code"
                        className="max-w-xs"
                        value={challengeCodes[item.id] || ""}
                        onChange={(e) =>
                          setChallengeCodes((prev) => ({ ...prev, [item.id]: e.target.value }))
                        }
                      />
                      <Button
                        size="sm"
                        isLoading={verifyingId === item.id}
                        onClick={() => handleChallengeSubmit(item.id)}
                      >
                        Confirm ownership
                      </Button>
                    </div>
                  )}

                  {item.verification_status === "rejected" && (
                    <p className="text-xs text-muted-foreground flex items-center gap-1.5">
                      <ShieldAlert className="h-3.5 w-3.5" />
                      Verify your policy number and registration, or contact support for manual help.
                    </p>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
