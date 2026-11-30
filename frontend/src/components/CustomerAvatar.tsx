import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

interface CustomerAvatarProps {
  name?: string | null;
  email?: string | null;
  avatarUrl?: string | null;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const SIZE_CLASSES = {
  sm: "h-8 w-8 text-xs",
  md: "h-11 w-11 text-sm",
  lg: "h-20 w-20 text-xl",
} as const;

export function getCustomerInitials(name?: string | null, email?: string | null): string {
  const cleanName = name?.trim();
  if (cleanName) {
    const parts = cleanName.split(/\s+/).filter(Boolean);
    const first = parts[0] ?? "";
    const last = parts[parts.length - 1] ?? "";
    if (parts.length >= 2 && first && last) {
      return `${first.charAt(0)}${last.charAt(0)}`.toUpperCase();
    }
    if (first) {
      return first.slice(0, 2).toUpperCase();
    }
  }
  const cleanEmail = email?.trim();
  if (cleanEmail) {
    return cleanEmail.charAt(0).toUpperCase();
  }
  return "CU";
}

export function CustomerAvatar({
  name,
  email,
  avatarUrl,
  size = "md",
  className,
}: CustomerAvatarProps) {
  const [imageError, setImageError] = useState(false);

  useEffect(() => {
    setImageError(false);
  }, [avatarUrl]);

  const initials = getCustomerInitials(name, email);

  if (avatarUrl && !imageError) {
    return (
      <img
        src={avatarUrl}
        alt={`${name || "Customer"} profile picture`}
        onError={() => setImageError(true)}
        className={cn(
          "rounded-full border object-cover bg-muted shrink-0",
          SIZE_CLASSES[size],
          className
        )}
      />
    );
  }

  return (
    <div
      aria-label={`${name || "Customer"} avatar initials`}
      className={cn(
        "flex shrink-0 items-center justify-center rounded-full border bg-primary/10 font-semibold text-primary select-none",
        SIZE_CLASSES[size],
        className
      )}
    >
      {initials}
    </div>
  );
}
