import { describe, expect, it } from "vitest";
import { normalizePhoneE164, registerSchema, resetPasswordSchema } from "@/lib/validators";

describe("Phase 1 frontend validators", () => {
  it("normalizes Indian +91 numbers to E.164", () => {
    expect(normalizePhoneE164("+91", "98765 43210")).toBe("+919876543210");
  });

  it("rejects weak passwords and mismatched confirmations", () => {
    const res = registerSchema.safeParse({
      fullName: "Karthik S",
      email: "KARTHIK@EXAMPLE.COM",
      countryCode: "+91",
      mobileNumber: "9876543210",
      password: "weak",
      confirmPassword: "wrong",
      acceptTermsAndPrivacy: true,
    });
    expect(res.success).toBe(false);
  });

  it("rejects unaccepted terms and invalid Indian mobile prefix", () => {
    const res = registerSchema.safeParse({
      fullName: "Karthik S",
      email: "karthik@example.com",
      countryCode: "+91",
      mobileNumber: "1234567890",
      password: "StrongPassword!123",
      confirmPassword: "StrongPassword!123",
      acceptTermsAndPrivacy: false,
    });
    expect(res.success).toBe(false);
  });

  it("validates strong registration and password reset payloads", () => {
    const reg = registerSchema.safeParse({
      fullName: "Karthik Subramanian",
      email: "KARTHIK@Example.com",
      countryCode: "+91",
      mobileNumber: "9876543210",
      password: "StrongPassword!123",
      confirmPassword: "StrongPassword!123",
      acceptTermsAndPrivacy: true,
    });
    expect(reg.success).toBe(true);
    if (reg.success) {
      expect(reg.data.email).toBe("karthik@example.com");
    }

    const reset = resetPasswordSchema.safeParse({
      password: "NewStrongPassword!123",
      confirmPassword: "NewStrongPassword!123",
    });
    expect(reset.success).toBe(true);
  });
});
