import { afterEach, describe, expect, it, vi } from "vitest";

import { apiRequest, resetCsrfToken } from "./client";
import { getSystemHealth } from "./health";

afterEach(() => {
  resetCsrfToken();
  vi.unstubAllGlobals();
});

describe("system health API", () => {
  it("returns the health payload when the API responds successfully", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ status: "ok", application: "ok", database: "ok" }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(getSystemHealth()).resolves.toEqual({
      status: "ok",
      application: "ok",
      database: "ok",
    });
  });

  it("preserves a degraded health payload when the API returns 503", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ status: "degraded", application: "ok", database: "unavailable" }),
          { status: 503, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(getSystemHealth()).rejects.toMatchObject({
      name: "ApiError",
      status: 503,
      payload: { database: "unavailable" },
    });
  });

  it("returns a useful error when the backend cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network down")));

    await expect(getSystemHealth()).rejects.toThrow("The Django API could not be reached.");
  });
});

describe("apiRequest CSRF handling", () => {
  it("fetches a CSRF token and sends it with an unsafe JSON request", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrfToken: "masked-csrf-token" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ saved: true }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiRequest<{ saved: boolean }>("/api/v1/example/", {
        method: "POST",
        json: { value: "test" },
      }),
    ).resolves.toEqual({ saved: true });

    const [, requestOptions] = fetchMock.mock.calls[1] as [RequestInfo | URL, RequestInit];
    expect(new Headers(requestOptions.headers).get("X-CSRFToken")).toBe("masked-csrf-token");
    expect(requestOptions.body).toBe(JSON.stringify({ value: "test" }));
    expect(requestOptions.credentials).toBe("same-origin");
  });
});
