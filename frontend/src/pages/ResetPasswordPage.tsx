import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AuthLayout } from "@/components/AuthLayout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import { getSupabaseClient } from "@/lib/supabase";
import { resetPasswordSchema } from "@/lib/validators";

type ResetValues = z.infer<typeof resetPasswordSchema>;

export function ResetPasswordPage() {
  const navigate = useNavigate();
  const supabase = getSupabaseClient();
  const { signOutAll } = useAuth();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ResetValues>({
    resolver: zodResolver(resetPasswordSchema),
  });

  const onSubmit = async (values: ResetValues) => {
    setErrorMsg(null);
    const { error } = await supabase.auth.updateUser({ password: values.password });
    if (error) {
      setErrorMsg(
        "Your password reset link may have expired or already been used. Request a new reset link."
      );
      return;
    }

    try {
      await apiRequest("/auth/events", {
        method: "POST",
        body: JSON.stringify({ event_type: "password_reset_completed", outcome: "success" }),
      });
    } catch {
      // Non-fatal
    }

    // Revoke other active sessions after password reset for security
    await signOutAll();
    setSuccess(true);
  };

  return (
    <AuthLayout
      title="Choose a new password"
      subtitle="After resetting, prior sessions will be signed out for security"
    >
      <Card>
        <CardContent className="pt-6 space-y-4">
          {errorMsg && (
            <Alert variant="destructive">
              <AlertDescription>{errorMsg}</AlertDescription>
            </Alert>
          )}
          {success ? (
            <div className="space-y-4">
              <Alert variant="success">
                <AlertDescription>
                  Your password has been updated and older sessions have been signed out.
                </AlertDescription>
              </Alert>
              <Button className="w-full" onClick={() => navigate("/login")}>
                Sign in with new password
              </Button>
            </div>
          ) : (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <div className="space-y-1.5">
                <Label htmlFor="password">New password</Label>
                <Input
                  id="password"
                  type="password"
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.password)}
                  {...register("password")}
                />
                {errors.password && (
                  <p className="text-xs text-destructive" role="alert">
                    {errors.password.message}
                  </p>
                )}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="confirmPassword">Confirm new password</Label>
                <Input
                  id="confirmPassword"
                  type="password"
                  autoComplete="new-password"
                  aria-invalid={Boolean(errors.confirmPassword)}
                  {...register("confirmPassword")}
                />
                {errors.confirmPassword && (
                  <p className="text-xs text-destructive" role="alert">
                    {errors.confirmPassword.message}
                  </p>
                )}
              </div>
              <Button type="submit" className="w-full" isLoading={isSubmitting}>
                Update password
              </Button>
            </form>
          )}
          <p className="text-center text-xs text-muted-foreground">
            Need a new link?{" "}
            <Link to="/forgot-password" className="text-primary hover:underline">
              Request password reset
            </Link>
          </p>
        </CardContent>
      </Card>
    </AuthLayout>
  );
}
