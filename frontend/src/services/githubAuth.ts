import { env, isSupabaseConfigured } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";

export async function signInWithGithub() {
  if (!isSupabaseConfigured()) {
    return {
      data: { provider: "github" as const, url: null },
      error: new Error(
        "Supabase authentication is not configured. Check VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY."
      ),
    };
  }

  const supabase = getSupabaseClient();
  const { data, error } = await supabase.auth.signInWithOAuth({
    provider: "github",
    options: {
      redirectTo: `${env.appUrl}/auth/callback`,
      scopes: "read:user user:email",
    },
  });

  if (error) {
    console.error("GitHub login failed:", error.message);
    return { data: null, error };
  }

  return { data, error: null };
}
