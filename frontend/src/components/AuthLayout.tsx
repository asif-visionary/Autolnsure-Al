import React from "react";
import { ShieldCheck } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { isSupabaseConfigured } from "@/lib/env";

export function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  const configured = isSupabaseConfigured();

  return (
    <div className="min-h-screen bg-background text-foreground flex flex-col lg:grid lg:grid-cols-12">
      {/* Brand Trust Panel (Desktop) */}
      <div className="hidden lg:col-span-5 lg:flex lg:flex-col lg:justify-between bg-primary p-10 text-primary-foreground">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="h-7 w-7" aria-hidden="true" />
          <span className="text-xl font-bold tracking-tight">AutoInsure AI</span>
        </div>
        <div className="space-y-6">
          <h2 className="text-3xl font-bold leading-tight">
            Transparent automobile insurance protection, verified from day one.
          </h2>
          <ul className="space-y-3 text-sm text-primary-foreground/90">
            <li>• End-to-end encrypted authentication & TOTP multi-factor security</li>
            <li>• Strict policyholder ownership verification before linking policies</li>
            <li>• Private document handling & transparent claim tracking</li>
          </ul>
        </div>
        <p className="text-xs text-primary-foreground/75">
          Protected under AutoInsure AI Security & DPDP Privacy Controls
        </p>
      </div>

      {/* Form Panel */}
      <main className="flex flex-1 flex-col items-center justify-center p-4 sm:p-8 lg:col-span-7">
        <div className="w-full max-w-md space-y-6">
          <div className="flex items-center gap-2 lg:hidden">
            <ShieldCheck className="h-6 w-6 text-primary" aria-hidden="true" />
            <span className="text-lg font-bold">AutoInsure AI</span>
          </div>

          {!configured && (
            <Alert variant="warning">
              <AlertTitle>Supabase configuration required</AlertTitle>
              <AlertDescription>
                Configure <code>VITE_SUPABASE_URL</code> and{" "}
                <code>VITE_SUPABASE_PUBLISHABLE_KEY</code> in <code>frontend/.env</code> to enable
                live sign-in, OAuth, and OTP verification.
              </AlertDescription>
            </Alert>
          )}

          <div className="space-y-1.5">
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            <p className="text-sm text-muted-foreground">{subtitle}</p>
          </div>

          {children}
        </div>
      </main>
    </div>
  );
}
