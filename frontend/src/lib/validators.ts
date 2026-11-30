import { z } from "zod";

export const PASSWORD_POLICY_REGEX = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z\d]).{10,128}$/;

export const passwordSchema = z
  .string()
  .min(10, "Password must be at least 10 characters.")
  .max(128, "Password must be 128 characters or fewer.")
  .regex(
    PASSWORD_POLICY_REGEX,
    "Include uppercase, lowercase, a number, and a special character."
  );

export const COUNTRY_CODES = [
  { code: "+91", label: "India (+91)", iso: "IN" },
  { code: "+1", label: "United States / Canada (+1)", iso: "US" },
  { code: "+44", label: "United Kingdom (+44)", iso: "GB" },
  { code: "+65", label: "Singapore (+65)", iso: "SG" },
  { code: "+971", label: "UAE (+971)", iso: "AE" },
] as const;

export function normalizePhoneE164(countryCode: string, localNumber: string): string {
  const digits = localNumber.replace(/\D/g, "");
  const cleanCode = countryCode.startsWith("+") ? countryCode : `+${countryCode}`;
  return `${cleanCode}${digits}`;
}

export const registerSchema = z
  .object({
    fullName: z.string().trim().min(2, "Full name is required.").max(150),
    email: z.string().trim().email("Enter a valid email address.").toLowerCase(),
    countryCode: z.string().min(2),
    mobileNumber: z
      .string()
      .trim()
      .refine((v) => v.replace(/\D/g, "").length >= 7 && v.replace(/\D/g, "").length <= 15, {
        message: "Enter a valid mobile number (10 digits for India).",
      }),
    password: passwordSchema,
    confirmPassword: z.string(),
    acceptTermsAndPrivacy: z.literal(true, {
      errorMap: () => ({ message: "You must accept the Terms of Service and Privacy Policy." }),
    }),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match.",
    path: ["confirmPassword"],
  })
  .refine(
    (data) => {
      if (data.countryCode === "+91") {
        return /^[6-9]\d{9}$/.test(data.mobileNumber.replace(/\D/g, ""));
      }
      return true;
    },
    {
      message: "Enter a valid 10-digit Indian mobile number starting with 6–9.",
      path: ["mobileNumber"],
    }
  );

export const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address.").toLowerCase(),
  password: z.string().min(1, "Password is required."),
});

export const forgotPasswordSchema = z.object({
  email: z.string().trim().email("Enter a valid email address.").toLowerCase(),
});

export const resetPasswordSchema = z
  .object({
    password: passwordSchema,
    confirmPassword: z.string(),
  })
  .refine((d) => d.password === d.confirmPassword, {
    message: "Passwords do not match.",
    path: ["confirmPassword"],
  });

export const onboardingStep1Schema = z.object({
  firstName: z.string().trim().min(1, "First name is required.").max(80),
  lastName: z.string().trim().min(1, "Last name is required.").max(80),
  dateOfBirth: z.string().optional(),
  preferredLanguage: z.enum(["en", "ta"]),
});

export const onboardingStep3Schema = z.object({
  addressLine1: z.string().trim().min(3, "Street address is required.").max(255),
  addressLine2: z.string().trim().max(255).optional(),
  city: z.string().trim().min(2, "City is required.").max(100),
  state: z.string().trim().min(2, "State is required.").max(100),
  postalCode: z.string().trim().min(4, "Postal / PIN code is required.").max(20),
  countryCode: z.string().length(2),
});

export const policyLinkSchema = z.object({
  provider: z.string().trim().min(2, "Insurer / Provider name is required.").max(120),
  policyNumber: z.string().trim().min(4, "Enter a valid policy number.").max(64),
  vehicleRegistrationNumber: z
    .string()
    .trim()
    .min(4, "Enter a valid vehicle registration number.")
    .max(20),
  holderDob: z.string().optional(),
});

export const MAX_AVATAR_BYTES = 2 * 1024 * 1024;
export const ALLOWED_AVATAR_MIME_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;

export function validateAvatarFileClient(file: File): string | null {
  const lower = file.name.toLowerCase();
  if (lower.endsWith(".svg") || file.type === "image/svg+xml") {
    return "SVG files are not permitted for security reasons. Choose a JPEG, PNG, or WebP image.";
  }
  if (!ALLOWED_AVATAR_MIME_TYPES.includes(file.type as (typeof ALLOWED_AVATAR_MIME_TYPES)[number])) {
    return "Unsupported file format. Please upload a JPEG, PNG, or WebP image.";
  }
  if (file.size <= 0) {
    return "Selected image file appears empty.";
  }
  if (file.size > MAX_AVATAR_BYTES) {
    return "Image exceeds the 2 MB maximum size limit.";
  }
  return null;
}

export const profileUpdateSchema = z
  .object({
    firstName: z.string().trim().min(1, "First name is required.").max(80),
    lastName: z.string().trim().min(1, "Last name is required.").max(80),
    displayName: z.string().trim().max(150).optional().or(z.literal("")),
    dateOfBirth: z
      .string()
      .optional()
      .or(z.literal(""))
      .refine((val) => {
        if (!val) return true;
        const parsed = new Date(val);
        if (Number.isNaN(parsed.getTime())) return false;
        const today = new Date();
        let age = today.getFullYear() - parsed.getFullYear();
        const m = today.getMonth() - parsed.getMonth();
        if (m < 0 || (m === 0 && today.getDate() < parsed.getDate())) age -= 1;
        return age >= 18 && age <= 120;
      }, "Customer must be between 18 and 120 years old."),
    addressLine1: z.string().trim().min(3, "Street address is required.").max(255),
    addressLine2: z.string().trim().max(255).optional().or(z.literal("")),
    city: z.string().trim().min(2, "City is required.").max(100),
    state: z.string().trim().min(2, "State is required.").max(100),
    postalCode: z.string().trim().min(4, "PIN / postal code is required.").max(20),
    countryCode: z
      .string()
      .trim()
      .length(2, "Use a 2-letter country code.")
      .transform((v) => v.toUpperCase()),
    preferredLanguage: z.enum(["en", "ta"]),
  })
  .refine(
    (d) => (d.countryCode === "IN" ? /^\d{6}$/.test(d.postalCode) : true),
    {
      message: "Enter a valid 6-digit Indian PIN code.",
      path: ["postalCode"],
    }
  );

export const MAX_DOCUMENT_BYTES = 10 * 1024 * 1024;
export const ALLOWED_DOCUMENT_MIME_TYPES = [
  "application/pdf",
  "image/jpeg",
  "image/png",
  "image/webp",
] as const;

export function validateDocumentFileClient(file: File): string | null {
  const lower = file.name.toLowerCase();
  if (lower.endsWith(".svg") || file.type === "image/svg+xml" || lower.endsWith(".exe") || lower.endsWith(".js")) {
    return "Unsupported or unsafe file type. Upload a PDF, JPEG, PNG, or WebP document.";
  }
  if (!ALLOWED_DOCUMENT_MIME_TYPES.includes(file.type as (typeof ALLOWED_DOCUMENT_MIME_TYPES)[number])) {
    return "Unsupported file format. Only PDF, JPEG, PNG, and WebP are permitted.";
  }
  if (file.size <= 0) {
    return "Selected file appears empty.";
  }
  if (file.size > MAX_DOCUMENT_BYTES) {
    return "Document exceeds the 10 MB maximum file size.";
  }
  return null;
}

export const vehicleCreateSchema = z
  .object({
    registrationNumber: z.string().trim().min(5, "Registration number is required.").max(24),
    registrationState: z.string().trim().max(64).optional().or(z.literal("")),
    make: z.string().trim().min(1, "Manufacturer is required.").max(80),
    model: z.string().trim().min(1, "Model is required.").max(80),
    variant: z.string().trim().max(80).optional().or(z.literal("")),
    manufacturingYear: z.coerce.number().int().min(1980).max(2027),
    fuelType: z.enum(["petrol", "diesel", "cng", "ev", "hybrid"]),
    vehicleCategory: z.enum(["two_wheeler", "private_car", "commercial_ltv", "commercial_htv"]),
    usageType: z.enum(["private", "commercial"]),
    vin: z.string().trim().optional().or(z.literal("")),
    chassisNumber: z.string().trim().optional().or(z.literal("")),
    odometerKm: z.string().optional().or(z.literal("")),
    ownershipDeclaration: z.enum(["registered_owner", "authorized_driver", "leased_or_company"]),
  })
  .refine(
    (d) =>
      d.vehicleCategory === "commercial_ltv" || d.vehicleCategory === "commercial_htv"
        ? Boolean((d.vin && d.vin.length === 17) || (d.chassisNumber && d.chassisNumber.length >= 5))
        : true,
    {
      message: "Commercial vehicles require a 17-char VIN or chassis number.",
      path: ["chassisNumber"],
    }
  )
  .refine(
    (d) => (!d.vin ? true : /^[A-HJ-NPR-Za-hj-npr-z0-9]{17}$/.test(d.vin.replace(/[^A-Za-z0-9]/g, ""))),
    {
      message: "VIN must be 17 alphanumeric characters (excluding I, O, Q).",
      path: ["vin"],
    }
  );

export const policyChangeSchema = z.object({
  changeType: z.enum(["address_correction", "contact_correction", "vehicle_detail_correction", "nominee_update"]),
  proposedValue: z.string().trim().min(3, "Enter the proposed correction details.").max(250),
  notes: z.string().trim().max(500).optional().or(z.literal("")),
});

export const policyCancellationSchema = z.object({
  cancellationReason: z.string().trim().min(10, "Provide at least 10 characters explaining your cancellation reason.").max(1000),
  termsAcknowledged: z.literal(true, {
    errorMap: () => ({ message: "Please acknowledge that cancellation takes effect only after insurer confirmation." }),
  }),
});

export const claimInfoResponseSchema = z.object({
  responseText: z.string().trim().min(5, "Provide at least 5 characters in your response.").max(2000),
});

export const claimCorrectionSchema = z.object({
  fieldKey: z.enum(["accident_city", "accident_state", "accident_location_address", "accident_description"]),
  proposedValue: z.string().trim().min(2, "Provide the corrected value.").max(1000),
  explanation: z.string().trim().min(10, "Provide an explanation (min 10 chars).").max(1000),
});

export const claimWithdrawSchema = z.object({
  reason: z.string().trim().min(5, "Provide a withdrawal reason (min 5 chars).").max(500),
});
