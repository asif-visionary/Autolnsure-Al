import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { PincodeInput } from "@/components/location/PincodeInput";
import { PhoneVerificationCard } from "@/components/PhoneVerificationCard";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest, ApiClientError } from "@/lib/api";

interface OnboardingStatusPayload {
  onboarding_step: number;
  onboarding_completed: boolean;
  email_verified: boolean;
  phone_verified: boolean;
  missing_required_fields: string[];
  profile: {
    first_name: string | null;
    last_name: string | null;
    date_of_birth: string | null;
    address_line_1: string | null;
    address_line_2: string | null;
    city: string | null;
    state: string | null;
    postal_code: string | null;
    country_code: string;
    preferred_language: "en" | "ta";
  };
}

export function OnboardingPage() {
  const navigate = useNavigate();
  const { refreshAuth } = useAuth();

  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Step 1
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [dateOfBirth, setDateOfBirth] = useState("");
  const [preferredLanguage, setPreferredLanguage] = useState<"en" | "ta">("en");

  // Step 2 status
  const [emailVerified, setEmailVerified] = useState(false);
  const [phoneVerified, setPhoneVerified] = useState(false);

  // Step 3
  const [addressLine1, setAddressLine1] = useState("");
  const [addressLine2, setAddressLine2] = useState("");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [countryCode, setCountryCode] = useState("IN");

  // Step 4
  const [hasExistingPolicy, setHasExistingPolicy] = useState<boolean>(false);

  // Step 5
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [acceptPrivacy, setAcceptPrivacy] = useState(false);
  const [marketingEmail, setMarketingEmail] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const data = await apiRequest<OnboardingStatusPayload>("/customer/onboarding/status");
        if (data.onboarding_completed) {
          navigate("/customer/dashboard", { replace: true });
          return;
        }
        setStep(data.onboarding_step || 1);
        setEmailVerified(data.email_verified);
        setPhoneVerified(data.phone_verified);
        setFirstName(data.profile.first_name || "");
        setLastName(data.profile.last_name || "");
        setDateOfBirth(data.profile.date_of_birth || "");
        setPreferredLanguage(data.profile.preferred_language || "en");
        setAddressLine1(data.profile.address_line_1 || "");
        setAddressLine2(data.profile.address_line_2 || "");
        setCity(data.profile.city || "");
        setStateName(data.profile.state || "");
        setPostalCode(data.profile.postal_code || "");
        setCountryCode(data.profile.country_code || "IN");
      } catch (err) {
        setErrorMsg(
          err instanceof ApiClientError ? err.message : "Failed to load onboarding progress."
        );
      } finally {
        setLoading(false);
      }
    })();
  }, [navigate]);

  const handleSaveStep = async (targetStep: number) => {
    setErrorMsg(null);
    setSaving(true);
    try {
      let body: Record<string, unknown> = { step: targetStep };
      if (targetStep === 1) {
        body = {
          step: 1,
          first_name: firstName,
          last_name: lastName,
          date_of_birth: dateOfBirth || undefined,
          preferred_language: preferredLanguage,
        };
      } else if (targetStep === 3) {
        body = {
          step: 3,
          address_line_1: addressLine1,
          address_line_2: addressLine2 || undefined,
          city,
          state: stateName,
          postal_code: postalCode,
          country_code: countryCode,
        };
      } else if (targetStep === 4) {
        body = { step: 4, has_existing_policy: hasExistingPolicy };
      }

      const updated = await apiRequest<OnboardingStatusPayload>("/customer/onboarding/step", {
        method: "PUT",
        body: JSON.stringify(body),
      });
      setStep(Math.min(5, targetStep + 1));
      setEmailVerified(updated.email_verified);
      setPhoneVerified(updated.phone_verified);
      await refreshAuth();
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Could not save onboarding step.");
    } finally {
      setSaving(false);
    }
  };

  const handleComplete = async () => {
    setErrorMsg(null);
    if (!acceptTerms || !acceptPrivacy) {
      setErrorMsg("Please accept both Terms of Service and Privacy Policy to finish.");
      return;
    }
    setSaving(true);
    try {
      await apiRequest("/customer/onboarding/complete", {
        method: "POST",
        body: JSON.stringify({
          consents: [
            { consent_type: "terms_of_service", consent_version: "2026.1", granted: true },
            { consent_type: "privacy_policy", consent_version: "2026.1", granted: true },
            {
              consent_type: "email_marketing",
              consent_version: "2026.1",
              granted: marketingEmail,
            },
          ],
        }),
      });
      await refreshAuth();
      navigate(hasExistingPolicy ? "/policy-links" : "/dashboard", { replace: true });
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to complete onboarding.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <AppShell title="Customer Onboarding">
        <Card className="mx-auto max-w-2xl p-8">
          <p className="text-sm text-muted-foreground">Restoring your onboarding progress...</p>
        </Card>
      </AppShell>
    );
  }

  return (
    <AppShell title="Customer Onboarding">
      <div className="mx-auto max-w-2xl space-y-6">
        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs font-medium text-muted-foreground">
            <span>Step {step} of 5</span>
            <span>{step * 20}% Complete</span>
          </div>
          <Progress value={step * 20} aria-label="Onboarding progress" />
        </div>

        {errorMsg && (
          <Alert variant="destructive">
            <AlertDescription>{errorMsg}</AlertDescription>
          </Alert>
        )}

        <Card>
          <CardHeader>
            <CardTitle>
              {step === 1 && "Basic Information"}
              {step === 2 && "Contact & Mobile Verification"}
              {step === 3 && "Residential Address"}
              {step === 4 && "Existing Insurance Relationship"}
              {step === 5 && "Privacy Notice & Completion"}
            </CardTitle>
            <CardDescription>
              Your progress is saved automatically between steps.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {step === 1 && (
              <div className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="firstName">First name *</Label>
                    <Input
                      id="firstName"
                      value={firstName}
                      onChange={(e) => setFirstName(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="lastName">Last name *</Label>
                    <Input
                      id="lastName"
                      value={lastName}
                      onChange={(e) => setLastName(e.target.value)}
                    />
                  </div>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="dob">Date of birth (optional, 18+)</Label>
                    <Input
                      id="dob"
                      type="date"
                      value={dateOfBirth}
                      onChange={(e) => setDateOfBirth(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label>Preferred language</Label>
                    <Select
                      value={preferredLanguage}
                      onValueChange={(v) => setPreferredLanguage(v as "en" | "ta")}
                    >
                      <SelectTrigger>
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="en">English (en)</SelectItem>
                        <SelectItem value="ta">தமிழ் / Tamil (ta)</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </div>
                <div className="flex justify-end">
                  <Button isLoading={saving} onClick={() => handleSaveStep(1)}>
                    Save & Continue
                  </Button>
                </div>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-5">
                <div className="flex items-center justify-between rounded-md border p-3 text-sm">
                  <span>Email verification</span>
                  <span className="font-medium text-emerald-700 dark:text-emerald-400">
                    {emailVerified ? "Verified" : "Pending verification"}
                  </span>
                </div>
                <PhoneVerificationCard onVerified={() => setPhoneVerified(true)} />
                <div className="flex justify-between">
                  <Button variant="outline" onClick={() => setStep(1)}>
                    Back
                  </Button>
                  <Button
                    isLoading={saving}
                    disabled={!phoneVerified || !emailVerified}
                    onClick={() => handleSaveStep(2)}
                  >
                    Continue to Address
                  </Button>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-4">
                <div className="space-y-1.5">
                  <Label htmlFor="addr1">Address line 1 *</Label>
                  <Input
                    id="addr1"
                    value={addressLine1}
                    onChange={(e) => setAddressLine1(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="addr2">Address line 2 (optional)</Label>
                  <Input
                    id="addr2"
                    value={addressLine2}
                    onChange={(e) => setAddressLine2(e.target.value)}
                  />
                </div>
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="city">City *</Label>
                    <Input id="city" value={city} onChange={(e) => setCity(e.target.value)} />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="state">State *</Label>
                    <Input
                      id="state"
                      value={stateName}
                      onChange={(e) => setStateName(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <PincodeInput
                      id="postal"
                      label="PIN / Postal code"
                      required
                      value={postalCode}
                      onChange={setPostalCode}
                      onResolved={({ state, district }) => {
                        if (state && !stateName.trim()) setStateName(state);
                        if (district && !city.trim()) setCity(district);
                      }}
                    />
                  </div>
                </div>
                <div className="flex justify-between">
                  <Button variant="outline" onClick={() => setStep(2)}>
                    Back
                  </Button>
                  <Button isLoading={saving} onClick={() => handleSaveStep(3)}>
                    Save & Continue
                  </Button>
                </div>
              </div>
            )}

            {step === 4 && (
              <div className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Do you already have an automobile insurance policy you want to link after setup?
                  You can also skip this and link a policy anytime later.
                </p>
                <div className="grid gap-3 sm:grid-cols-2">
                  <button
                    type="button"
                    onClick={() => setHasExistingPolicy(true)}
                    className={`rounded-lg border p-4 text-left transition-colors ${
                      hasExistingPolicy ? "border-primary bg-primary/5" : "hover:bg-secondary/50"
                    }`}
                  >
                    <p className="font-medium">Yes, I have an existing policy</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Proceed to Policy Linking verification after onboarding.
                    </p>
                  </button>
                  <button
                    type="button"
                    onClick={() => setHasExistingPolicy(false)}
                    className={`rounded-lg border p-4 text-left transition-colors ${
                      !hasExistingPolicy ? "border-primary bg-primary/5" : "hover:bg-secondary/50"
                    }`}
                  >
                    <p className="font-medium">No, complete setup first</p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      Go directly to the Customer Dashboard.
                    </p>
                  </button>
                </div>
                <div className="flex justify-between">
                  <Button variant="outline" onClick={() => setStep(3)}>
                    Back
                  </Button>
                  <Button isLoading={saving} onClick={() => handleSaveStep(4)}>
                    Review & Consent
                  </Button>
                </div>
              </div>
            )}

            {step === 5 && (
              <div className="space-y-4">
                <div className="rounded-md border bg-secondary/40 p-4 text-xs leading-relaxed text-muted-foreground">
                  <p className="font-semibold text-foreground">
                    Privacy & DPDP Consent Notice (Version 2026.1)
                  </p>
                  <p className="mt-1">
                    AutoInsure AI processes your identity, contact, and address details strictly to
                    manage your customer account, verify policy ownership, and deliver requested
                    insurance services. Each consent purpose is recorded independently.
                  </p>
                </div>

                <div className="space-y-3">
                  <label className="flex items-start gap-2.5 text-sm">
                    <Checkbox
                      checked={acceptTerms}
                      onCheckedChange={(v) => setAcceptTerms(v === true)}
                    />
                    <span>I accept the AutoInsure AI Terms of Service (Required)</span>
                  </label>
                  <label className="flex items-start gap-2.5 text-sm">
                    <Checkbox
                      checked={acceptPrivacy}
                      onCheckedChange={(v) => setAcceptPrivacy(v === true)}
                    />
                    <span>I accept the Privacy Policy and data processing notice (Required)</span>
                  </label>
                  <label className="flex items-start gap-2.5 text-sm">
                    <Checkbox
                      checked={marketingEmail}
                      onCheckedChange={(v) => setMarketingEmail(v === true)}
                    />
                    <span>Receive optional renewal tips and product updates via email</span>
                  </label>
                </div>

                <div className="flex justify-between">
                  <Button variant="outline" onClick={() => setStep(4)}>
                    Back
                  </Button>
                  <Button isLoading={saving} onClick={handleComplete}>
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    Complete Onboarding
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
