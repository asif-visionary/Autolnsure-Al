import { useEffect, useState } from "react";
import { CheckCircle2, Smartphone } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAuth } from "@/contexts/AuthContext";
import { apiRequest } from "@/lib/api";
import { isSupabaseConfigured } from "@/lib/env";
import { getSupabaseClient } from "@/lib/supabase";
import { COUNTRY_CODES, normalizePhoneE164 } from "@/lib/validators";

export function PhoneVerificationCard({
  onVerified,
}: {
  onVerified?: (phoneE164: string) => void;
}) {
  const { authContext, refreshAuth } = useAuth();
  const supabase = getSupabaseClient();
  const configured = isSupabaseConfigured();

  const [countryCode, setCountryCode] = useState("+91");
  const [localNumber, setLocalNumber] = useState("");
  const [pendingPhone, setPendingPhone] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [attemptsLeft, setAttemptsLeft] = useState(5);
  const [sending, setSending] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [changingNumber, setChangingNumber] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = window.setInterval(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearInterval(t);
  }, [cooldown]);

  const sendOtp = async () => {
    if (!configured) {
      setErrorMsg("Mobile OTP requires live Supabase SMS provider configuration.");
      return;
    }
    const digits = localNumber.replace(/\D/g, "");
    if (countryCode === "+91" && !/^[6-9]\d{9}$/.test(digits)) {
      setErrorMsg("Enter a valid 10-digit Indian mobile number starting with 6–9.");
      return;
    }
    if (digits.length < 7 || digits.length > 15) {
      setErrorMsg("Enter a valid mobile number.");
      return;
    }

    const e164 = normalizePhoneE164(countryCode, localNumber);
    setErrorMsg(null);
    setSuccessMsg(null);
    setSending(true);
    try {
      const { error } = await supabase.auth.updateUser({ phone: e164 });
      if (error) {
        if (error.message.toLowerCase().includes("already")) {
          setErrorMsg("This mobile number is already linked to another account.");
        } else {
          setErrorMsg(
            "Unable to send OTP right now. Check SMS provider setup or wait before retrying."
          );
        }
        return;
      }
      setPendingPhone(e164);
      setCooldown(60);
      setAttemptsLeft(5);
      setSuccessMsg(`Verification code sent to ${e164}. Valid for 5 minutes.`);
    } finally {
      setSending(false);
    }
  };

  const verifyOtp = async () => {
    if (!pendingPhone || otpCode.trim().length !== 6) {
      setErrorMsg("Enter the 6-digit verification code.");
      return;
    }
    if (attemptsLeft <= 0) {
      setErrorMsg("Maximum verification attempts exceeded. Request a new OTP code.");
      return;
    }
    setErrorMsg(null);
    setVerifying(true);
    try {
      const { error } = await supabase.auth.verifyOtp({
        phone: pendingPhone,
        token: otpCode.trim(),
        type: "phone_change",
      });
      if (error) {
        setAttemptsLeft((a) => Math.max(0, a - 1));
        setErrorMsg("Invalid or expired OTP code. Please check the digits and try again.");
        return;
      }
      await supabase.auth.refreshSession();
      try {
        await apiRequest("/auth/events", {
          method: "POST",
          body: JSON.stringify({ event_type: "phone_verified", outcome: "success" }),
        });
      } catch {
        // Non-fatal
      }
      await refreshAuth();
      setChangingNumber(false);
      setPendingPhone(null);
      setOtpCode("");
      setSuccessMsg("Mobile number verified and confirmed.");
      onVerified?.(pendingPhone);
    } finally {
      setVerifying(false);
    }
  };

  const isAlreadyVerified = Boolean(authContext?.phone_verified && authContext?.phone_e164);

  return (
    <div className="space-y-4">
      <div className="rounded-md border bg-secondary/40 p-3 text-xs text-muted-foreground">
        <strong>Ownership verification vs. MFA:</strong> Verifying your mobile number confirms that
        you own this number for claim and policy alerts. To protect sign-ins with a second factor,
        enroll an authenticator app (TOTP MFA) in Security Settings.
      </div>

      {isAlreadyVerified && !changingNumber && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border p-4">
          <div className="flex items-center gap-3">
            <CheckCircle2 className="h-5 w-5 text-emerald-600" aria-hidden="true" />
            <div>
              <p className="text-sm font-medium">Verified mobile number</p>
              <p className="font-mono text-xs text-muted-foreground">{authContext?.phone_e164}</p>
            </div>
            <Badge variant="success">Verified</Badge>
          </div>
          <Button variant="outline" size="sm" onClick={() => setChangingNumber(true)}>
            Change number
          </Button>
        </div>
      )}

      {(!isAlreadyVerified || changingNumber) && (
        <div className="space-y-4">
          {errorMsg && (
            <Alert variant="destructive">
              <AlertDescription>{errorMsg}</AlertDescription>
            </Alert>
          )}
          {successMsg && (
            <Alert variant="success">
              <AlertDescription>{successMsg}</AlertDescription>
            </Alert>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="phone-input">Mobile number</Label>
            <div className="flex gap-2">
              <Select value={countryCode} onValueChange={setCountryCode}>
                <SelectTrigger className="w-[150px]" aria-label="Country calling code">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {COUNTRY_CODES.map((c) => (
                    <SelectItem key={c.code} value={c.code}>
                      {c.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                id="phone-input"
                type="tel"
                placeholder="9876543210"
                value={localNumber}
                onChange={(e) => setLocalNumber(e.target.value)}
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant={pendingPhone ? "outline" : "default"}
              disabled={cooldown > 0}
              isLoading={sending}
              onClick={sendOtp}
            >
              <Smartphone className="h-4 w-4" aria-hidden="true" />
              {cooldown > 0
                ? `Resend OTP in ${cooldown}s`
                : pendingPhone
                  ? "Resend OTP"
                  : "Send OTP"}
            </Button>
            {changingNumber && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setChangingNumber(false);
                  setPendingPhone(null);
                  setErrorMsg(null);
                }}
              >
                Cancel
              </Button>
            )}
          </div>

          {pendingPhone && (
            <div className="space-y-3 rounded-md border p-4">
              <div className="space-y-1.5">
                <Label htmlFor="otp-code">6-digit SMS code</Label>
                <Input
                  id="otp-code"
                  inputMode="numeric"
                  maxLength={6}
                  placeholder="123456"
                  className="font-mono tracking-widest"
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                />
                <p className="text-xs text-muted-foreground">
                  Remaining attempts for current code: {attemptsLeft}
                </p>
              </div>
              <Button
                type="button"
                className="w-full"
                isLoading={verifying}
                disabled={attemptsLeft <= 0}
                onClick={verifyOtp}
              >
                Verify mobile code
              </Button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
