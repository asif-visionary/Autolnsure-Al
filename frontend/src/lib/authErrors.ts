export interface AuthErrorLike {
  message?: string;
  status?: number;
  code?: string;
}

export function isEmailNotConfirmedError(error: AuthErrorLike | null | undefined): boolean {
  const msg = (error?.message ?? "").toLowerCase();
  const code = (error?.code ?? "").toLowerCase();
  return msg.includes("email not confirmed") || code === "email_not_confirmed";
}

export function mapSupabaseSignInError(
  error: AuthErrorLike | null | undefined,
  invalidCredentialsMessage = "Invalid email or password. Please check your credentials and try again."
): string {
  if (!error) return invalidCredentialsMessage;
  const msg = (error.message ?? "").toLowerCase();
  const code = (error.code ?? "").toLowerCase();
  const status = error.status ?? 0;

  if (isEmailNotConfirmedError(error)) {
    return "Your email address is not confirmed. Please verify your email before signing in.";
  }
  if (msg.includes("banned") || msg.includes("disabled") || code === "user_banned") {
    return "This account is disabled. Please contact support or your administrator.";
  }
  if (msg.includes("captcha")) {
    return "Security verification failed. Please complete the security check and try again.";
  }
  if (status === 429 || msg.includes("rate limit") || msg.includes("too many requests")) {
    return "Too many sign-in attempts. Please wait a moment and try again.";
  }
  if (
    msg.includes("failed to fetch") ||
    msg.includes("network") ||
    msg.includes("load failed") ||
    msg.includes("fetch")
  ) {
    return "Unable to reach the authentication service. Please check your connection and try again.";
  }
  if (status >= 500 || msg.includes("invalid api key") || msg.includes("unexpected_failure")) {
    return "Authentication service is temporarily unavailable or misconfigured. Please try again later.";
  }
  return invalidCredentialsMessage;
}
