import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import { z } from "zod";
import { AuthLayout } from "@/components/AuthLayout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { useAuth } from "@/contexts/AuthContext";
import { env, isSupabaseConfigured } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";
import { loginSchema } from "@/lib/validators";

type LoginFormValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { syncBackendSession } = useAuth();
  const supabase = getSupabaseClient();
  const configured = isSupabaseConfigured();

  const [showPassword, setShowPassword] = useState(false);
  const [magicLinkEmail, setMagicLinkEmail] = useState("");
  const [magicLinkMode, setMagicLinkMode] = useState(false);
  const [magicLinkSent, setMagicLinkSent] = useState(false);
  const [magicLinkBusy, setMagicLinkBusy] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(() => {
    const reason = searchParams.get("reason");
    if (reason === "expired") return "Your session expired for your security. Please sign in again.";
    return null;
  });
  const [oauthLoading, setOauthLoading] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (values: LoginFormValues) => {
    if (!configured) {
      setErrorMessage("Authentication service is not configured in this environment.");
      return;
    }
    setErrorMessage(null);

    const { data, error } = await supabase.auth.signInWithPassword({
      email: values.email,
      password: values.password,
    });

    if (error) {
      if (error.message.toLowerCase().includes("email not confirmed")) {
        navigate(`/verify-email?email=${encodeURIComponent(values.email)}`);
        return;
      }
      setErrorMessage("Invalid email or password. Please check your credentials and try again.");
      return;
    }

    const { data: aalData } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
    if (aalData && aalData.nextLevel === "aal2" && aalData.currentLevel !== "aal2") {
      navigate("/mfa/challenge");
      return;
    }

    const ctx = await syncBackendSession(data.session?.access_token, { provider: "email" });
    if (!ctx) {
      setErrorMessage("Signed in, but failed to sync your profile. Please retry.");
      return;
    }
    navigate(ctx.onboarding_completed ? "/dashboard" : "/onboarding");
  };

  const handleOAuth = async (provider: "google" | "github" | "azure") => {
    if (!configured) {
      setErrorMessage("Authentication service is not configured.");
      return;
    }
    setErrorMessage(null);
    setOauthLoading(provider);

    const { error } = await supabase.auth.signInWithOAuth({
      provider,
      options: {
        redirectTo: `${env.appUrl}/auth/callback`,
        scopes: provider === "azure" ? "email profile openid" : undefined,
      },
    });
    if (error) {
      setOauthLoading(null);
      setErrorMessage("Sign-in with this provider is currently unavailable. Please try again.");
    }
  };

  const handleMagicLink = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!configured) {
      setErrorMessage("Authentication service is not configured.");
      return;
    }
    const normalized = magicLinkEmail.trim().toLowerCase();
    if (!normalized || !normalized.includes("@")) {
      setErrorMessage("Enter a valid email address for magic-link sign-in.");
      return;
    }
    setErrorMessage(null);
    setMagicLinkBusy(true);
    try {
      const { error } = await supabase.auth.signInWithOtp({
        email: normalized,
        options: { emailRedirectTo: `${env.appUrl}/auth/callback` },
      });
      if (error && error.message.toLowerCase().includes("rate limit")) {
        setErrorMessage("Too many magic-link requests. Wait a few minutes before retrying.");
        return;
      }
      setMagicLinkSent(true);
    } finally {
      setMagicLinkBusy(false);
    }
  };

  return (
    <AuthLayout
      title="Sign in to AutoInsure AI"
      subtitle="Access your policies, onboarding, and security controls"
    >
      <Card>
        <CardContent className="pt-6 space-y-5">
          {errorMessage && (
            <Alert variant="destructive">
              <AlertDescription>{errorMessage}</AlertDescription>
            </Alert>
          )}

          <div className="grid gap-2.5">
            {env.enableGoogleOAuth && (
              <Button
                type="button"
                variant="outline"
                isLoading={oauthLoading === "google"}
                disabled={!configured || Boolean(oauthLoading)}
                onClick={() => handleOAuth("google")}
              >
                Continue with Google
              </Button>
            )}
            {env.enableGitHubOAuth && (
              <Button
                type="button"
                variant="outline"
                isLoading={oauthLoading === "github"}
                disabled={!configured || Boolean(oauthLoading)}
                onClick={() => handleOAuth("github")}
              >
                Continue with GitHub
              </Button>
            )}
            {env.enableMicrosoftOAuth && (
              <Button
                type="button"
                variant="outline"
                isLoading={oauthLoading === "azure"}
                disabled={!configured || Boolean(oauthLoading)}
                onClick={() => handleOAuth("azure")}
              >
                Continue with Microsoft
              </Button>
            )}
          </div>

          <div className="relative flex items-center py-1">
            <Separator className="flex-1" />
            <span className="px-3 text-xs uppercase text-muted-foreground">or with email</span>
            <Separator className="flex-1" />
          </div>

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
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
              <div className="flex items-center justify-between">
                <Label htmlFor="password">Password</Label>
                <Link
                  to="/forgot-password"
                  className="text-xs font-medium text-primary hover:underline"
                >
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  aria-invalid={Boolean(errors.password)}
                  className="pr-10"
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-2.5 text-muted-foreground hover:text-foreground"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && (
                <p className="text-xs text-destructive" role="alert">
                  {errors.password.message}
                </p>
              )}
            </div>

            <Button type="submit" className="w-full" isLoading={isSubmitting}>
              Sign in
            </Button>
          </form>

          <div className="text-center">
            <button
              type="button"
              onClick={() => {
                setMagicLinkMode((m) => !m);
                setMagicLinkSent(false);
                setErrorMessage(null);
              }}
              className="text-xs font-medium text-primary hover:underline"
            >
              {magicLinkMode ? "Hide magic-link sign-in" : "Sign in with a one-time email link"}
            </button>
          </div>

          {magicLinkMode && (
            <form onSubmit={handleMagicLink} className="space-y-3 rounded-md border p-3" noValidate>
              {magicLinkSent ? (
                <p className="text-xs text-emerald-700 dark:text-emerald-400">
                  If an eligible account exists, a one-time sign-in link has been sent to your
                  email.
                </p>
              ) : (
                <>
                  <Label htmlFor="magic-email" className="text-xs">
                    One-time sign-in email
                  </Label>
                  <div className="flex gap-2">
                    <Input
                      id="magic-email"
                      type="email"
                      placeholder="karthik@example.com"
                      value={magicLinkEmail}
                      onChange={(e) => setMagicLinkEmail(e.target.value)}
                    />
                    <Button type="submit" size="sm" variant="outline" isLoading={magicLinkBusy}>
                      Send link
                    </Button>
                  </div>
                </>
              )}
            </form>
          )}

          <div className="space-y-2 text-center text-xs text-muted-foreground">
            <p>
              New to AutoInsure AI?{" "}
              <Link to="/register" className="font-semibold text-primary hover:underline">
                Create customer account
              </Link>
            </p>
            <p>
              By signing in, you agree to our{" "}
              <a href="#terms" className="underline">
                Terms of Service
              </a>{" "}
              and{" "}
              <a href="#privacy" className="underline">
                Privacy Policy
              </a>
              .
            </p>
          </div>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
