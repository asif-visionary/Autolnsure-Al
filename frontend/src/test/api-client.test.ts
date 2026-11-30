import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest, ApiClientError, registerUnauthorizedHandler } from "@/lib/api";

vi.mock("@/lib/supabase", () => ({
  getSupabaseClient: () => ({
    auth: {
      getSession: vi.fn().mockResolvedValue({ data: { session: { access_token: "jwt-1" } } }),
    },
  }),
}));

vi.mock("@/lib/env", () => ({
  env: {
    apiBaseUrl: "http://localhost:8000/api/v1",
  },
}));

describe("apiRequest resilience (timeout & session expiry)", () => {
  afterEach(() => {
    registerUnauthorizedHandler(null);
    vi.restoreAllMocks();
  });

  it("throws TIMEOUT_ERROR (408) cleanly when server stalls past timeoutMs", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => {
            reject(new DOMException("Aborted", "AbortError"));
          });
        })
    );

    await expect(apiRequest("/customer/dashboard", { timeoutMs: 25 })).rejects.toMatchObject({
      code: "TIMEOUT_ERROR",
      status: 408,
    });
  });

  it("invokes unauthorized handler on 401 session expiry", async () => {
    const onUnauthorized = vi.fn();
    registerUnauthorizedHandler(onUnauthorized);

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { code: "TOKEN_EXPIRED", message: "Your session has expired." },
        }),
        { status: 401, headers: { "Content-Type": "application/json" } }
      )
    );

    try {
      await apiRequest("/customer/dashboard");
      expect.unreachable("Expected ApiClientError");
    } catch (err) {
      expect(err).toBeInstanceOf(ApiClientError);
      expect((err as ApiClientError).status).toBe(401);
      expect((err as ApiClientError).code).toBe("TOKEN_EXPIRED");
    }
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });
});
