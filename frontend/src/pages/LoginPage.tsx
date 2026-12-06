import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import { z } from "zod";
import { AuthLayout } from "@/components/AuthLayout";
import {
  TurnstileWidget,
  type TurnstileWidgetHandle,
} from "@/components/security/TurnstileWidget";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { useAuth } from "@/contexts/AuthContext";
import { env, isSupabaseConfigured } from "@/lib/env";
import { isEmailNotConfirmedError, mapSupabaseSignInError } from "@/lib/authErrors";
import { getRoleDashboardPath, normalizeRole } from "@/lib/roles";
import { getSupabaseClient, signInWithGoogle } from "@/lib/supabase";
import { loginSchema } from "@/lib/validators";
import { signInWithGithub } from "@/services/githubAuth";
import { isTurnstileEnabled } from "@/services/security/turnstileService";

type LoginFormValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { syncBackendSession, syncError } = useAuth();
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
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const turnstileRef = useRef<TurnstileWidgetHandle | null>(null);
  const turnstileRequired = isTurnstileEnabled();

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
    if (turnstileRequired && !captchaToken) {
      setErrorMessage("Please complete the security verification before signing in.");
      return;
    }
    setErrorMessage(null);

    const { data, error } = await supabase.auth.signInWithPassword({
      email: values.email,
      password: values.password,
      options: captchaToken ? { captchaToken } : undefined,
    });
    turnstileRef.current?.reset();

    if (error) {
      if (isEmailNotConfirmedError(error)) {
        navigate(`/verify-email?email=${encodeURIComponent(values.email)}`);
        return;
      }
      setErrorMessage(
        mapSupabaseSignInError(
          error,
          "Invalid email or password. Please check your credentials and try again."
        )
      );
      return;
    }

    const { data: aalData } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
    if (aalData && aalData.nextLevel === "aal2" && aalData.currentLevel !== "aal2") {
      navigate("/mfa/challenge");
      return;
    }

    const ctx = await syncBackendSession(data.session?.access_token, { provider: "email" });
    if (!ctx) {
      setErrorMessage(
        syncError || "Signed in, but failed to sync your profile. Please retry."
      );
      return;
    }
    const role = normalizeRole(ctx.role);
    if (role !== "customer") {
      navigate(getRoleDashboardPath(role), { replace: true });
      return;
    }
    navigate(ctx.onboarding_completed ? "/customer/dashboard" : "/onboarding", { replace: true });
  };

  const handleOAuth = async (provider: "google" | "github" | "azure") => {
    if (!configured) {
      setErrorMessage("Authentication service is not configured.");
      return;
    }
    if (oauthLoading || isSubmitting) return;
    setErrorMessage(null);
    setOauthLoading(provider);

    const { error } =
      provider === "google"
        ? await signInWithGoogle()
        : provider === "github"
          ? await signInWithGithub()
          : await supabase.auth.signInWithOAuth({
              provider,
              options: {
                redirectTo: `${env.appUrl}/auth/callback`,
                scopes: provider === "azure" ? "email profile openid" : undefined,
              },
            });
    if (error) {
      setOauthLoading(null);
      setErrorMessage(
        provider === "google"
          ? "Unable to start Google sign-in right now. Please try again."
          : provider === "github"
            ? "Unable to start GitHub sign-in right now. Please try again."
            : "Sign-in with this provider is currently unavailable. Please try again."
      );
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
                className="w-full gap-2.5"
                isLoading={oauthLoading === "google"}
                disabled={!configured || Boolean(oauthLoading) || isSubmitting}
                onClick={() => handleOAuth("google")}
              >
                <svg
                  className="h-4 w-4 shrink-0"
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                >
                  <path
                    fill="#4285F4"
                    d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
                  />
                  <path
                    fill="#34A853"
                    d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
                  />
                  <path
                    fill="#EA4335"
                    d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
                  />
                </svg>
                <span>
                  {oauthLoading === "google" ? "Redirecting to Google..." : "Continue with Google"}
                </span>
              </Button>
            )}
            {env.enableGitHubOAuth && (
              <Button
                type="button"
                variant="outline"
                className="w-full gap-2.5"
                isLoading={oauthLoading === "github"}
                disabled={!configured || Boolean(oauthLoading) || isSubmitting}
                onClick={() => handleOAuth("github")}
              >
                <svg
                  className="h-4 w-4 shrink-0 fill-current"
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                >
                  <path d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0 0 24 12c0-6.63-5.37-12-12-12Z" />
                </svg>
                <span>
                  {oauthLoading === "github" ? "Redirecting to GitHub..." : "Continue with GitHub"}
                </span>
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
                  className="absolute right-0.5 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-md text-muted-foreground hover:text-foreground"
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

            <TurnstileWidget action="login" ref={turnstileRef} onTokenChange={setCaptchaToken} />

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
