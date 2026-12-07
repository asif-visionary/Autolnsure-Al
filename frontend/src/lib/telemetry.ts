/**
 * Safe, PII-free frontend telemetry reporter.
 * Never transmits tokens, passwords, form values, or query-string parameters.
 */

export type ClientTelemetryEventType =
  | "js_error"
  | "api_failure"
  | "route_load_error"
  | "navigation_timing";

export interface ClientTelemetryPayload {
  event_type: ClientTelemetryEventType;
  route: string;
  error_code?: string;
  duration_ms?: number;
  message?: string;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";

export function reportClientTelemetry(payload: ClientTelemetryPayload): void {
  try {
    const cleanRoute = (payload.route || "/").split("?")[0]?.slice(0, 160) || "/";
    const body = JSON.stringify({
      event_type: payload.event_type,
      route: cleanRoute,
      error_code: payload.error_code?.slice(0, 64),
      duration_ms: payload.duration_ms,
      message: (payload.message || "").slice(0, 240),
    });
    const url = `${API_BASE}/api/v1/telemetry/client-events`;
    if (typeof navigator !== "undefined" && typeof navigator.sendBeacon === "function") {
      const blob = new Blob([body], { type: "application/json" });
      navigator.sendBeacon(url, blob);
      return;
    }
    void fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      keepalive: true,
    }).catch(() => undefined);
  } catch {
    // Telemetry must never break UI rendering
  }
}
