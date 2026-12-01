import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { Session, User } from "@supabase/supabase-js";
import { useQueryClient } from "@tanstack/react-query";
import { apiRequest, ApiClientError, registerUnauthorizedHandler } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";

export interface AuthContextData {
  user_id: string;
  email: string | null;
  email_verified: boolean;
  phone_e164: string | null;
  phone_verified: boolean;
  role: string;
  account_status: string;
  aal: string;
  onboarding_step: number;
  onboarding_completed: boolean;
  onboarding_completed_at: string | null;
  preferred_language: string;
  display_name: string | null;
}

interface AuthState {
  session: Session | null;
  user: User | null;
  authContext: AuthContextData | null;
  isLoading: boolean;
  isOffline: boolean;
  syncError: string | null;
  aalRequired: boolean;
  syncBackendSession: (
    accessToken?: string,
    extra?: Record<string, string | undefined>
  ) => Promise<AuthContextData | null>;
  refreshAuth: () => Promise<void>;
  signOut: () => Promise<void>;
  signOutAll: () => Promise<void>;
}

const AuthContext = createContext<AuthState | undefined>(undefined);
const LOGOUT_CHANNEL = "autoinsure_auth_sync";

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const supabase = useMemo(() => getSupabaseClient(), []);
  const queryClient = useQueryClient();

  const [session, setSession] = useState<Session | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [authContext, setAuthContext] = useState<AuthContextData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [aalRequired, setAalRequired] = useState(false);
  const [isOffline, setIsOffline] = useState(!navigator.onLine);
  const inFlightSyncRef = useRef<{ token: string; promise: Promise<AuthContextData | null> } | null>(
    null
  );

  const clearClientCaches = useCallback(() => {
    setSession(null);
    setUser(null);
    setAuthContext(null);
    setAalRequired(false);
    setSyncError(null);
    queryClient.clear();
    sessionStorage.clear();
  }, [queryClient]);

  const checkAalRequirement = useCallback(async () => {
    try {
      const { data } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
      if (data && data.nextLevel === "aal2" && data.currentLevel !== "aal2") {
        setAalRequired(true);
      } else {
        setAalRequired(false);
      }
    } catch {
      setAalRequired(false);
    }
  }, [supabase]);

  const syncBackendSession = useCallback(
    async (
      accessToken?: string,
      extra?: Record<string, string | undefined>
    ): Promise<AuthContextData | null> => {
      const tokenKey = accessToken || "";
      if (tokenKey && inFlightSyncRef.current?.token === tokenKey) {
        return inFlightSyncRef.current.promise;
      }

      const runSync = async (): Promise<AuthContextData | null> => {
        try {
          setSyncError(null);
          const body = extra ? JSON.stringify(extra) : undefined;
          const data = await apiRequest<AuthContextData>(
            "/auth/session-sync",
            { method: "POST", body },
            accessToken
          );
          setAuthContext(data);
          return data;
        } catch (err) {
          if (err instanceof ApiClientError) {
            if (err.code === "SESSION_REVOKED" || err.code === "TOKEN_EXPIRED") {
              await supabase.auth.signOut({ scope: "local" });
              clearClientCaches();
              return null;
            }
            setSyncError(err.message);
          } else {
            setSyncError("Unable to synchronize your session with AutoInsure AI.");
          }
          return null;
        } finally {
          if (inFlightSyncRef.current?.token === tokenKey) {
            inFlightSyncRef.current = null;
          }
        }
      };

      const promise = runSync();
      if (tokenKey) {
        inFlightSyncRef.current = { token: tokenKey, promise };
      }
      return promise;
    },
    [clearClientCaches, supabase]
  );

  const refreshAuth = useCallback(async () => {
    const { data } = await supabase.auth.getSession();
    setSession(data.session);
    setUser(data.session?.user ?? null);
    if (data.session?.access_token) {
      await checkAalRequirement();
      await syncBackendSession(data.session.access_token);
    } else {
      setAuthContext(null);
    }
  }, [checkAalRequirement, supabase, syncBackendSession]);

  useEffect(() => {
    registerUnauthorizedHandler(async () => {
      await supabase.auth.signOut({ scope: "local" });
      clearClientCaches();
    });
    return () => {
      registerUnauthorizedHandler(null);
    };
  }, [clearClientCaches, supabase]);

  useEffect(() => {
    const onOnline = () => setIsOffline(false);
    const onOffline = () => setIsOffline(true);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        await refreshAuth();
      } finally {
        if (mounted) setIsLoading(false);
      }
    })();

    const { data: listener } = supabase.auth.onAuthStateChange(async (event, nextSession) => {
      if (!mounted) return;
      setSession(nextSession);
      setUser(nextSession?.user ?? null);
      if (event === "SIGNED_OUT" || !nextSession) {
        clearClientCaches();
      } else if (event === "SIGNED_IN" || event === "TOKEN_REFRESHED" || event === "USER_UPDATED") {
        await checkAalRequirement();
        await syncBackendSession(nextSession.access_token);
      }
    });

    // Cross-tab logout sync (EC-AUTH-10 & EC-AI-06)
    let bc: BroadcastChannel | null = null;
    if (typeof BroadcastChannel !== "undefined") {
      bc = new BroadcastChannel(LOGOUT_CHANNEL);
      bc.onmessage = (msg) => {
        if (msg.data?.type === "SIGNED_OUT") {
          void supabase.auth.signOut({ scope: "local" });
          clearClientCaches();
        }
      };
    }

    return () => {
      mounted = false;
      listener.subscription.unsubscribe();
      bc?.close();
    };
  }, [checkAalRequirement, clearClientCaches, refreshAuth, supabase, syncBackendSession]);

  const signOut = useCallback(async () => {
    await supabase.auth.signOut({ scope: "local" });
    clearClientCaches();
    if (typeof BroadcastChannel !== "undefined") {
      const bc = new BroadcastChannel(LOGOUT_CHANNEL);
      bc.postMessage({ type: "SIGNED_OUT" });
      bc.close();
    }
  }, [clearClientCaches, supabase]);

  const signOutAll = useCallback(async () => {
    try {
      await apiRequest("/auth/logout-all", { method: "POST" });
    } catch {
      // Proceed to clear local Supabase session regardless
    }
    await supabase.auth.signOut({ scope: "global" });
    clearClientCaches();
    if (typeof BroadcastChannel !== "undefined") {
      const bc = new BroadcastChannel(LOGOUT_CHANNEL);
      bc.postMessage({ type: "SIGNED_OUT" });
      bc.close();
    }
  }, [clearClientCaches, supabase]);

  return (
    <AuthContext.Provider
      value={{
        session,
        user,
        authContext,
        isLoading,
        isOffline,
        syncError,
        aalRequired,
        syncBackendSession,
        refreshAuth,
        signOut,
        signOutAll,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
