import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { env, isSupabaseConfigured } from "./env";

let _client: SupabaseClient | null = null;

export function getSupabaseClient(): SupabaseClient {
  if (!_client) {
    if (!isSupabaseConfigured()) {
      console.warn(
        "Supabase is not configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY (or VITE_SUPABASE_PUBLISHABLE_KEY)."
      );
    }
    const url = env.supabaseUrl || "https://unconfigured.supabase.co";
    const key = env.supabasePublishableKey || "sb_publishable_unconfigured";
    _client = createClient(url, key, {
      auth: {
        flowType: "pkce",
        autoRefreshToken: true,
        persistSession: true,
        detectSessionInUrl: false,
      },
    });
  }
  return _client;
}

export async function signInWithGoogle() {
  if (!isSupabaseConfigured()) {
    return {
      data: { provider: "google" as const, url: null },
      error: new Error(
        "Supabase authentication is not configured. Check VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY."
      ),
    };
  }

  const supabase = getSupabaseClient();
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: "google",
    options: {
      redirectTo: `${env.appUrl}/auth/callback`,
    },
  });

  if (error) {
    console.error("Google login failed:", error.message);
  }

  return { data, error };
}
