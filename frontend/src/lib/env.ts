const trimEnv = (val: string | undefined, fallback = ""): string =>
  typeof val === "string" ? val.trim() : fallback;

const parseBool = (val: string | undefined, fallback = false): boolean => {
  if (!val) return fallback;
  return val.trim().toLowerCase() === "true";
};

export const env = {
  supabaseUrl: trimEnv(import.meta.env.VITE_SUPABASE_URL),
  supabasePublishableKey: trimEnv(import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY),
  apiBaseUrl: trimEnv(import.meta.env.VITE_API_BASE_URL, "http://localhost:8000/api/v1"),
  appUrl: trimEnv(import.meta.env.VITE_APP_URL, window.location.origin),
  enableGoogleOAuth: parseBool(import.meta.env.VITE_ENABLE_GOOGLE_OAUTH, true),
  enableGitHubOAuth: parseBool(import.meta.env.VITE_ENABLE_GITHUB_OAUTH, true),
  enableMicrosoftOAuth: parseBool(import.meta.env.VITE_ENABLE_MICROSOFT_OAUTH, false),
  enableIdentityLinking: parseBool(import.meta.env.VITE_ENABLE_IDENTITY_LINKING, false),
};

export const isSupabaseConfigured = (): boolean =>
  Boolean(
    env.supabaseUrl &&
      env.supabasePublishableKey &&
      !env.supabaseUrl.includes("your-project-ref") &&
      !env.supabasePublishableKey.includes("replace_me")
  );
