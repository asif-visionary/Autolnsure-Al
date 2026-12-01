import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import { z } from "zod";
import { AuthLayout } from "@/components/AuthLayout";
import {
  TurnstileWidget,
  type TurnstileWidgetHandle,
} from "@/components/security/TurnstileWidget";
import { isTurnstileEnabled } from "@/services/security/turnstileService";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAuth } from "@/contexts/AuthContext";
import { env, isSupabaseConfigured } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";
import { COUNTRY_CODES, normalizePhoneE164, registerSchema } from "@/lib/validators";

type RegisterFormValues = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const navigate = useNavigate();
  const { syncBackendSession } = useAuth();
  const supabase = getSupabaseClient();
  const configured = isSupabaseConfigured();

  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);
  const [genericSuccess, setGenericSuccess] = useState<string | null>(null);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const turnstileRef = useRef<TurnstileWidgetHandle | null>(null);
  const turnstileRequired = isTurnstileEnabled();

  const {
    register,
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      fullName: "",
      email: "",
      countryCode: "+91",
      mobileNumber: "",
      password: "",
      confirmPassword: "",
      acceptTermsAndPrivacy: undefined as unknown as true,
    },
  });

  const onSubmit = async (values: RegisterFormValues) => {
    if (!configured) {
      setServerError("Registration requires live Supabase credentials in frontend/.env.");
      return;
    }
    if (turnstileRequired && !captchaToken) {
      setServerError("Please complete the security verification before creating an account.");
      return;
    }
    setServerError(null);
    setGenericSuccess(null);

    const phoneE164 = normalizePhoneE164(values.countryCode, values.mobileNumber);

    const { data, error } = await supabase.auth.signUp({
      email: values.email,
      password: values.password,
      options: {
        emailRedirectTo: `${env.appUrl}/auth/callback`,
        captchaToken: captchaToken ?? undefined,
        data: {
          full_name: values.fullName.trim(),
        },
      },
    });
    turnstileRef.current?.reset();

    if (error) {
      if (error.message.toLowerCase().includes("rate limit")) {
        setServerError("Too many registration attempts. Please wait a few minutes and try again.");
        return;
      }
      // Generic message avoids exposing whether an email is already registered
      setGenericSuccess(
        "If this email is eligible for registration, a verification link has been sent. Please check your inbox."
      );
      return;
    }

    if (data.session?.access_token) {
      const ctx = await syncBackendSession(data.session.access_token, {
        provider: "email",
        display_name: values.fullName.trim(),
        phone_e164: phoneE164,
        accepted_terms_version: "2026.1",
        accepted_privacy_version: "2026.1",
      });
      if (ctx) {
        navigate("/onboarding");
        return;
      }
    }

    navigate(`/verify-email?email=${encodeURIComponent(values.email)}`);
  };

  return (
    <AuthLayout
      title="Create your customer account"
      subtitle="Register securely to manage vehicles, policies, and claims"
    >
      <Card>
        <CardContent className="pt-6 space-y-4">
          {serverError && (
            <Alert variant="destructive">
              <AlertDescription>{serverError}</AlertDescription>
            </Alert>
          )}
          {genericSuccess && (
            <Alert variant="info">
              <AlertDescription>{genericSuccess}</AlertDescription>
            </Alert>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <Label htmlFor="fullName">Full name</Label>
              <Input
                id="fullName"
                placeholder="Karthik Subramanian"
                autoComplete="name"
                aria-invalid={Boolean(errors.fullName)}
                {...register("fullName")}
              />
              {errors.fullName && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.fullName.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="email">Email address</Label>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                placeholder="karthik@example.com"
                aria-invalid={Boolean(errors.email)}
                {...register("email")}
              />
              {errors.email && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.email.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="mobileNumber">Mobile number</Label>
              <div className="flex gap-2">
                <Controller
                  name="countryCode"
                  control={control}
                  render={({ field }) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger className="w-[140px]" aria-label="Country code">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {COUNTRY_CODES.map((c) => (
                          <SelectItem key={c.code} value={c.code}>
                            {c.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
                <Input
                  id="mobileNumber"
                  type="tel"
                  placeholder="9876543210"
                  autoComplete="tel-national"
                  aria-invalid={Boolean(errors.mobileNumber)}
                  {...register("mobileNumber")}
                />
              </div>
              {errors.mobileNumber && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.mobileNumber.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <div className="relative">
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.password)}
                  className="pr-10"
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-2.5 text-muted-foreground"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              <p className="text-xs text-muted-foreground">
                Minimum 10 characters with uppercase, lowercase, number, and symbol.
              </p>
              {errors.password && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.password.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="confirmPassword">Confirm password</Label>
              <Input
                id="confirmPassword"
                type="password"
                autoComplete="new-password"
                aria-invalid={Boolean(errors.confirmPassword)}
                {...register("confirmPassword")}
              />
              {errors.confirmPassword && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.confirmPassword.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-start gap-2.5">
                <Controller
                  name="acceptTermsAndPrivacy"
                  control={control}
                  render={({ field }) => (
                    <Checkbox
                      id="acceptTerms"
                      checked={field.value === true}
                      onCheckedChange={(checked) => field.onChange(checked === true)}
                    />
                  )}
                />
                <Label htmlFor="acceptTerms" className="text-xs font-normal leading-relaxed">
                  I agree to the AutoInsure AI Terms of Service and Privacy Policy (v2026.1) and
                  consent to account verification processing.
                </Label>
              </div>
              {errors.acceptTermsAndPrivacy && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.acceptTermsAndPrivacy.message}
                </p>
              )}
            </div>

            <TurnstileWidget action="register" ref={turnstileRef} onTokenChange={setCaptchaToken} />

            <Button type="submit" className="w-full" isLoading={isSubmitting}>
              Create account
            </Button>
          </form>

          <p className="text-center text-xs text-muted-foreground">
            Already registered?{" "}
            <Link to="/login" className="font-semibold text-primary hover:underline">
              Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
