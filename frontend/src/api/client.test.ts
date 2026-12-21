import { afterEach, describe, expect, it, vi } from "vitest";
import { apiRequest, resetCsrfToken } from "./client";

afterEach(() => {
  resetCsrfToken();
  vi.unstubAllGlobals();
});

describe("apiRequest", () => {
  it("does not bootstrap CSRF for a safe GET request", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ results: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest<{ results: unknown[] }>("/api/v1/example/")).resolves.toEqual({ results: [] });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/example/");
  });

  it("converts validation responses into ApiError instances", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ reason: ["A required reason is missing."] }), {
          status: 400,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(apiRequest("/api/v1/example/")).rejects.toMatchObject({
      name: "ApiError",
      status: 400,
      message: "reason: A required reason is missing.",
    });
  });

  it("reuses the CSRF token until explicitly reset", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrfToken: "first-token" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ saved: true }), {
          status: 201,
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

    await apiRequest("/api/v1/first/", { method: "POST", json: { value: 1 } });
    await apiRequest("/api/v1/second/", { method: "POST", json: { value: 2 } });

    expect(fetchMock).toHaveBeenCalledTimes(3);
    const secondMutation = fetchMock.mock.calls[2][1] as RequestInit;
    expect(new Headers(secondMutation.headers).get("X-CSRFToken")).toBe("first-token");
  });

  it("fetches a fresh token after resetCsrfToken", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrfToken: "first-token" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ csrfToken: "rotated-token" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/api/v1/first/", { method: "POST", json: {} });
    resetCsrfToken();
    await apiRequest("/api/v1/second/", { method: "POST", json: {} });

    const secondMutation = fetchMock.mock.calls[3][1] as RequestInit;
    expect(new Headers(secondMutation.headers).get("X-CSRFToken")).toBe("rotated-token");
  });

  it("reports backend network failures with a stable message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("network down")));
    await expect(apiRequest("/api/v1/example/")).rejects.toThrow("The Django API could not be reached.");
  });
});
