import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  apiRequest,
  getAccessToken,
  postRefresh,
  SESSION_EXPIRED_EVENT,
  setAccessToken,
} from "./apiClient";

describe("apiClient single-flight 401 refresh", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    setAccessToken("expired-jwt");
    document.cookie = "ac_csrf_token=csrf-123; path=/";
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    setAccessToken(null);
  });

  it("deduplicates concurrent 401 refreshes into a single /auth/refresh call and retries once", async () => {
    let refreshCalls = 0;
    fetchMock.mockImplementation(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        refreshCalls += 1;
        await new Promise((r) => setTimeout(r, 20));
        return new Response(JSON.stringify({ access_token: "fresh-jwt" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      const headers = new Headers(init?.headers);
      const auth = headers.get("Authorization");
      if (auth === "Bearer fresh-jwt") {
        return new Response(JSON.stringify({ ok: url }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify({ error: { message: "Expired" } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    });

    const [a, b] = await Promise.all([
      apiRequest<{ ok: string }>("/a", { auth: true }),
      apiRequest<{ ok: string }>("/b", { auth: true }),
    ]);

    expect(refreshCalls).toBe(1);
    expect(getAccessToken()).toBe("fresh-jwt");
    expect(a.ok).toContain("/a");
    expect(b.ok).toContain("/b");
  });

  it("clears token and emits session-expired when refresh fails without looping", async () => {
    const expiredListener = vi.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, expiredListener);

    let refreshCalls = 0;
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        refreshCalls += 1;
        return new Response("{}", { status: 401 });
      }
      return new Response(JSON.stringify({ error: { message: "Unauthorized" } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      });
    });

    await expect(apiRequest("/protected", { auth: true })).rejects.toThrow();
    expect(refreshCalls).toBe(1);
    expect(getAccessToken()).toBeNull();
    expect(expiredListener).toHaveBeenCalledTimes(1);

    window.removeEventListener(SESSION_EXPIRED_EVENT, expiredListener);
  });

  it("does not trigger refresh for /auth/login 401", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { message: "Invalid credentials" } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(apiRequest("/auth/login", { method: "POST", auth: true })).rejects.toThrow(
      "Invalid credentials",
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("retries /auth/refresh once after a 409 conflict during concurrent refresh", async () => {
    fetchMock
      .mockResolvedValueOnce(new Response(JSON.stringify({ error: { message: "Refresh already in progress." } }), { status: 409 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ access_token: "recovered-jwt" }), { status: 200 }));

    const res = await postRefresh();
    expect(res.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
