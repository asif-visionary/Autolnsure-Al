import { env } from "./env";
import { getSupabaseClient } from "./supabase";

export interface ApiErrorDetail {
  field: string;
  issue: string;
}

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;
  readonly requestId: string;
  readonly details: ApiErrorDetail[];

  constructor(
    code: string,
    message: string,
    status: number,
    requestId = "",
    details: ApiErrorDetail[] = []
  ) {
    super(message);
    this.code = code;
    this.status = status;
    this.requestId = requestId;
    this.details = details;
  }
}

type UnauthorizedHandler = () => void | Promise<void>;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function registerUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

async function getAccessToken(): Promise<string | null> {
  const supabase = getSupabaseClient();
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

export interface ApiRequestOptions extends RequestInit {
  timeoutMs?: number;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
  tokenOverride?: string | null
): Promise<T> {
  const { timeoutMs = 15_000, signal: externalSignal, ...fetchOptions } = options;
  const token = tokenOverride !== undefined ? tokenOverride : await getAccessToken();
  const headers = new Headers(fetchOptions.headers);
  if (!headers.has("Content-Type") && fetchOptions.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const controller = new AbortController();
  let timedOut = false;
  const timerId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const forwardAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort();
    else externalSignal.addEventListener("abort", forwardAbort, { once: true });
  }

  let response: Response;
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      ...fetchOptions,
      headers,
      signal: controller.signal,
    });
  } catch (err) {
    if (timedOut) {
      throw new ApiClientError(
        "TIMEOUT_ERROR",
        "The request timed out before AutoInsure AI responded. Please try again.",
        408
      );
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiClientError("REQUEST_ABORTED", "Request was cancelled.", 0);
    }
    throw new ApiClientError(
      "NETWORK_ERROR",
      "Unable to reach AutoInsure AI servers. Please check your connection.",
      0
    );
  } finally {
    clearTimeout(timerId);
    if (externalSignal) {
      externalSignal.removeEventListener("abort", forwardAbort);
    }
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const errObj =
      parsed && typeof parsed === "object" && "error" in parsed
        ? (
            parsed as {
              error: {
                code?: string;
                message?: string;
                details?: ApiErrorDetail[];
                request_id?: string;
              };
            }
          ).error
        : null;
    const errorCode = errObj?.code || `HTTP_${response.status}`;
    if (response.status === 401 && unauthorizedHandler) {
      void unauthorizedHandler();
    }
    throw new ApiClientError(
      errorCode,
      errObj?.message || "An unexpected error occurred.",
      response.status,
      errObj?.request_id || response.headers.get("X-Request-ID") || "",
      errObj?.details || []
    );
  }

  return parsed as T;
}
