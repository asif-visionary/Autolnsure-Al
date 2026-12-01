import { env } from "@/lib/env";

export function isTurnstileEnabled(): boolean {
  return Boolean(
    env.turnstileSiteKey &&
      !env.turnstileSiteKey.includes("replace_me")
  );
}

export function getTurnstileSiteKey(): string {
  return env.turnstileSiteKey;
}
