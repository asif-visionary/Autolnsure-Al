import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { env, isSupabaseConfigured } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";
import { forgotPasswordSchema } from "@/lib/validators";

type ForgotValues = z.infer<typeof forgotPasswordSchema>;

export function ForgotPasswordPage() {
  const supabase = getSupabaseClient();
  const configured = isSupabaseConfigured();
  const [submitted, setSubmitted] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const turnstileRef = useRef<TurnstileWidgetHandle | null>(null);
  const turnstileRequired = isTurnstileEnabled();

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotValues>({
    resolver: zodResolver(forgotPasswordSchema),
  });

  const onSubmit = async (values: ForgotValues) => {
    if (!configured) {
      setErrorMsg("Password reset requires live Supabase configuration.");
      return;
    }
    if (turnstileRequired && !captchaToken) {
      setErrorMsg("Please complete the security verification before requesting a reset link.");
      return;
    }
    setErrorMsg(null);
    const { error } = await supabase.auth.resetPasswordForEmail(values.email, {
      redirectTo: `${env.appUrl}/auth/callback?type=recovery`,
      captchaToken: captchaToken ?? undefined,
    });
    turnstileRef.current?.reset();
    if (error && error.message.toLowerCase().includes("rate limit")) {
      setErrorMsg("Too many reset requests. Please wait a few minutes.");
      return;
    }
    // Always display generic message to avoid account enumeration
    setSubmitted(true);
  };

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="Enter your account email to receive recovery instructions"
    >
      <Card>
        <CardContent className="pt-6 space-y-4">
          {errorMsg && (
            <Alert variant="destructive">
              <AlertDescription>{errorMsg}</AlertDescription>
            </Alert>
          )}
          {submitted ? (
            <Alert variant="success">
              <AlertDescription>
                If an AutoInsure AI account matches that email, a password reset link has been sent.
                Check your inbox and follow the secure link.
              </AlertDescription>
            </Alert>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <Label htmlFor="email">Email address</Label>
                <Input
                  id="email"
                  type="email"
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
              <TurnstileWidget
                action="forgot_password"
                ref={turnstileRef}
                onTokenChange={setCaptchaToken}
              />
              <Button type="submit" className="w-full" isLoading={isSubmitting}>
                Send reset link
              </Button>
            </form>
          )}

          <p className="text-center text-xs text-muted-foreground">
            Remembered your password?{" "}
            <Link to="/login" className="font-semibold text-primary hover:underline">
              Back to sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
