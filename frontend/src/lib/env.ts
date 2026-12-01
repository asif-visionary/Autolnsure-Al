const trimEnv = (val: string | undefined, fallback = ""): string =>
  typeof val === "string" ? val.trim() : fallback;

const parseBool = (val: string | undefined, fallback = false): boolean => {
  if (!val) return fallback;
  return val.trim().toLowerCase() === "true";
};

function defaultApiBaseUrl(): string {
  if (
    typeof window !== "undefined" &&
    !["localhost", "127.0.0.1"].includes(window.location.hostname)
  ) {
    return "/api/v1";
  }
  return "http://localhost:8000/api/v1";
}

const supabaseKey =
  trimEnv(import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY) ||
  trimEnv(import.meta.env.VITE_SUPABASE_ANON_KEY);

export const env = {
  supabaseUrl: trimEnv(import.meta.env.VITE_SUPABASE_URL),
  supabasePublishableKey: supabaseKey,
  apiBaseUrl: trimEnv(import.meta.env.VITE_API_BASE_URL, defaultApiBaseUrl()),
  appUrl: trimEnv(import.meta.env.VITE_APP_URL, window.location.origin),
  enableGoogleOAuth: parseBool(import.meta.env.VITE_ENABLE_GOOGLE_OAUTH, true),
  enableGitHubOAuth: parseBool(import.meta.env.VITE_ENABLE_GITHUB_OAUTH, true),
  enableMicrosoftOAuth: parseBool(import.meta.env.VITE_ENABLE_MICROSOFT_OAUTH, false),
  enableIdentityLinking: parseBool(import.meta.env.VITE_ENABLE_IDENTITY_LINKING, false),
  maplibreStyleUrl: trimEnv(
    import.meta.env.VITE_MAPLIBRE_STYLE_URL,
    "https://tiles.openfreemap.org/styles/liberty"
  ),
  turnstileSiteKey: trimEnv(import.meta.env.VITE_TURNSTILE_SITE_KEY),
};

export const isSupabaseConfigured = (): boolean =>
  Boolean(
    env.supabaseUrl &&
      /^https?:\/\//.test(env.supabaseUrl) &&
      env.supabasePublishableKey &&
      !env.supabaseUrl.includes("your-project-ref") &&
      !env.supabasePublishableKey.includes("replace_me")
  );
