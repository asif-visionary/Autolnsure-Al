import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, CheckCircle2, Lock, Save } from "lucide-react";
import { z } from "zod";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiRequest, ApiClientError } from "@/lib/api";
import { profileUpdateSchema } from "@/lib/validators";
import type { CustomerProfileData } from "@/types/dashboard";

type ProfileFormValues = z.infer<typeof profileUpdateSchema>;

export function ProfileForm({
  profile,
  onSaved,
}: {
  profile: CustomerProfileData;
  onSaved: (updated: CustomerProfileData) => void;
}) {
  const [serverError, setServerError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty, isSubmitting },
  } = useForm<ProfileFormValues>({
    resolver: zodResolver(profileUpdateSchema),
    defaultValues: {
      firstName: profile.first_name ?? "",
      lastName: profile.last_name ?? "",
      displayName: profile.display_name ?? "",
      dateOfBirth: profile.date_of_birth ?? "",
      addressLine1: profile.address_line_1 ?? "",
      addressLine2: profile.address_line_2 ?? "",
      city: profile.city ?? "",
      state: profile.state ?? "",
      postalCode: profile.postal_code ?? "",
      countryCode: profile.country_code || "IN",
      preferredLanguage: profile.preferred_language === "ta" ? "ta" : "en",
    },
  });

  useEffect(() => {
    reset({
      firstName: profile.first_name ?? "",
      lastName: profile.last_name ?? "",
      displayName: profile.display_name ?? "",
      dateOfBirth: profile.date_of_birth ?? "",
      addressLine1: profile.address_line_1 ?? "",
      addressLine2: profile.address_line_2 ?? "",
      city: profile.city ?? "",
      state: profile.state ?? "",
      postalCode: profile.postal_code ?? "",
      countryCode: profile.country_code || "IN",
      preferredLanguage: profile.preferred_language === "ta" ? "ta" : "en",
    });
  }, [profile, reset]);

  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (isDirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [isDirty]);

  const onSubmit = async (values: ProfileFormValues) => {
    setServerError(null);
    setSavedNotice(null);
    try {
      const updated = await apiRequest<CustomerProfileData>("/customer/profile", {
        method: "PATCH",
        body: JSON.stringify({
          first_name: values.firstName,
          last_name: values.lastName,
          display_name: values.displayName ? values.displayName : null,
          date_of_birth: values.dateOfBirth ? values.dateOfBirth : null,
          address_line_1: values.addressLine1,
          address_line_2: values.addressLine2 ? values.addressLine2 : null,
          city: values.city,
          state: values.state,
          postal_code: values.postalCode,
          country_code: values.countryCode,
          preferred_language: values.preferredLanguage,
          expected_updated_at: profile.updated_at,
        }),
      });
      onSaved(updated);
      reset({
        firstName: updated.first_name ?? "",
        lastName: updated.last_name ?? "",
        displayName: updated.display_name ?? "",
        dateOfBirth: updated.date_of_birth ?? "",
        addressLine1: updated.address_line_1 ?? "",
        addressLine2: updated.address_line_2 ?? "",
        city: updated.city ?? "",
        state: updated.state ?? "",
        postalCode: updated.postal_code ?? "",
        countryCode: updated.country_code || "IN",
        preferredLanguage: updated.preferred_language === "ta" ? "ta" : "en",
      });
      setSavedNotice("Your profile details were updated.");
    } catch (err) {
      setServerError(
        err instanceof ApiClientError ? err.message : "Could not save profile changes right now."
      );
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">Personal &amp; Address Information</CardTitle>
        <CardDescription>
          Changes to verified email or mobile number must go through dedicated OTP/verification
          workflows and cannot be overridden here.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {/* Read-only Auth-Controlled Fields */}
        <div className="grid gap-3 rounded-lg border bg-muted/30 p-3.5 sm:grid-cols-2 text-xs">
          <div className="space-y-1">
            <span className="flex items-center gap-1 text-muted-foreground">
              <Lock className="h-3 w-3" aria-hidden="true" /> Email Address
            </span>
            <p className="font-medium text-foreground break-all">{profile.email || "Not set"}</p>
            <div className="flex items-center gap-2">
              <Badge variant={profile.email_verified ? "success" : "warning"}>
                {profile.email_verified ? "Verified" : "Unverified"}
              </Badge>
              {!profile.email_verified && (
                <Link to="/verify-email" className="text-primary underline">
                  Verify email
                </Link>
              )}
            </div>
          </div>

          <div className="space-y-1">
            <span className="flex items-center gap-1 text-muted-foreground">
              <Lock className="h-3 w-3" aria-hidden="true" /> Mobile Number
            </span>
            <p className="font-mono font-medium text-foreground">
              {profile.phone_e164 || "Not linked"}
            </p>
            <div className="flex items-center gap-2">
              <Badge variant={profile.phone_verified ? "success" : "warning"}>
                {profile.phone_verified ? "OTP Verified" : "Pending OTP"}
              </Badge>
              <Link to="/verify-phone" className="text-primary underline">
                {profile.phone_verified ? "Update via OTP" : "Verify mobile"}
              </Link>
            </div>
          </div>
        </div>

        {serverError && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" aria-hidden="true" />
            <AlertDescription>{serverError}</AlertDescription>
          </Alert>
        )}
        {savedNotice && (
          <Alert variant="success">
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            <AlertDescription>{savedNotice}</AlertDescription>
          </Alert>
        )}

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="firstName">First Name *</Label>
              <Input
                id="firstName"
                aria-invalid={Boolean(errors.firstName)}
                aria-describedby={errors.firstName ? "firstName-error" : undefined}
                {...register("firstName")}
              />
              {errors.firstName && (
                <p id="firstName-error" className="text-xs text-destructive">
                  {errors.firstName.message}
                </p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="lastName">Last Name *</Label>
              <Input
                id="lastName"
                aria-invalid={Boolean(errors.lastName)}
                aria-describedby={errors.lastName ? "lastName-error" : undefined}
                {...register("lastName")}
              />
              {errors.lastName && (
                <p id="lastName-error" className="text-xs text-destructive">
                  {errors.lastName.message}
                </p>
              )}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="displayName">Display Name (Optional)</Label>
              <Input id="displayName" {...register("displayName")} />
              {errors.displayName && (
                <p className="text-xs text-destructive">{errors.displayName.message}</p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="dateOfBirth">Date of Birth (Optional — used for policy linking)</Label>
              <Input id="dateOfBirth" type="date" {...register("dateOfBirth")} />
              {errors.dateOfBirth && (
                <p className="text-xs text-destructive">{errors.dateOfBirth.message}</p>
              )}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="addressLine1">Address Line 1 *</Label>
            <Input
              id="addressLine1"
              aria-invalid={Boolean(errors.addressLine1)}
              aria-describedby={errors.addressLine1 ? "addressLine1-error" : undefined}
              {...register("addressLine1")}
            />
            {errors.addressLine1 && (
              <p id="addressLine1-error" className="text-xs text-destructive">
                {errors.addressLine1.message}
              </p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="addressLine2">Address Line 2 (Optional)</Label>
            <Input id="addressLine2" {...register("addressLine2")} />
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="city">City *</Label>
              <Input
                id="city"
                aria-invalid={Boolean(errors.city)}
                aria-describedby={errors.city ? "city-error" : undefined}
                {...register("city")}
              />
              {errors.city && (
                <p id="city-error" className="text-xs text-destructive">
                  {errors.city.message}
                </p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="state">State *</Label>
              <Input
                id="state"
                aria-invalid={Boolean(errors.state)}
                aria-describedby={errors.state ? "state-error" : undefined}
                {...register("state")}
              />
              {errors.state && (
                <p id="state-error" className="text-xs text-destructive">
                  {errors.state.message}
                </p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="postalCode">PIN / Postal Code *</Label>
              <Input
                id="postalCode"
                className="font-mono"
                aria-invalid={Boolean(errors.postalCode)}
                aria-describedby={errors.postalCode ? "postalCode-error" : undefined}
                {...register("postalCode")}
              />
              {errors.postalCode && (
                <p id="postalCode-error" className="text-xs text-destructive">
                  {errors.postalCode.message}
                </p>
              )}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="countryCode">Country Code *</Label>
              <Input id="countryCode" maxLength={2} className="uppercase" {...register("countryCode")} />
              {errors.countryCode && (
                <p className="text-xs text-destructive">{errors.countryCode.message}</p>
              )}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="preferredLanguage">Preferred Language</Label>
              <select
                id="preferredLanguage"
                {...register("preferredLanguage")}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="en">English (EN)</option>
                <option value="ta">தமிழ் (Tamil)</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
            <p className="text-xs text-muted-foreground">
              {isDirty ? "You have unsaved changes." : "All saved changes are up to date."}
            </p>
            <Button type="submit" disabled={isSubmitting || !isDirty}>
              <Save className="h-4 w-4" aria-hidden="true" />
              {isSubmitting ? "Saving..." : "Save Profile Changes"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
