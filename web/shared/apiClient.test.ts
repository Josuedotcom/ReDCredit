import { beforeEach, describe, expect, it, vi } from "vitest";

// The whole point of this file is to exercise the REAL `apiClient.ts` (not
// a mock of the module, see `Login.test.tsx`), so only the transport layer
// is replaced. `openapi-fetch` reads `globalThis.fetch` once, at
// `createClient()` time (module load), so the stub must be in place before
// `./apiClient` is ever imported — hence the dynamic import below instead
// of a static one, which would be hoisted above this stub.
const fetchMock = vi.fn();
vi.stubGlobal("fetch", fetchMock);

const { apiClient, getToken, setToken } = await import("./apiClient");

describe("apiClient 401 interceptor (AD-11, I/O matrix: 401 on any call post-login)", () => {
  beforeEach(() => {
    localStorage.clear();
    fetchMock.mockReset();
  });

  it("clears the stored token when any request comes back 401", async () => {
    setToken("stale-token");
    expect(getToken()).toBe("stale-token");

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: "no_autenticado", message: "No autenticado" } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      })
    );

    await apiClient.GET("/auth/me");

    expect(getToken()).toBeNull();
  });

  it("leaves the stored token untouched on a non-401 response", async () => {
    setToken("valid-token");

    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ id: 1, nombre: "Ana", login: "ana" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );

    await apiClient.GET("/auth/me");

    expect(getToken()).toBe("valid-token");
  });
});
