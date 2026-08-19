import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

// I/O matrix: happy login. `Login.test.tsx` mocks the entire `apiClient`
// module, so it only proves `localStorage` gets a token — never that `App`
// (`Gate`) actually swaps `Login` for `Shell`, or that `Shell` renders the
// `nombre` `GET /auth/me` returns. This file mocks only `fetch` (the
// transport `apiClient.ts` sits on top of) so the real `apiClient.ts` and
// `auth.ts` code runs end to end.
//
// `openapi-fetch` reads `globalThis.fetch` once, at `createClient()` time
// (`apiClient.ts` module load), so the stub must exist before `App` (and
// its transitive import of `apiClient.ts`) is ever imported — hence the
// dynamic import below instead of a static one, which the module loader
// would hoist above this stub.
const fetchMock = vi.fn();
vi.stubGlobal("fetch", fetchMock);

const { default: App } = await import("./App");
const { queryClient } = await import("@/shared/queryClient");

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("App (Gate + Shell) — happy login end to end", () => {
  beforeEach(() => {
    localStorage.clear();
    queryClient.clear();
    fetchMock.mockReset();
  });

  it("stores the JWT, swaps Login for Shell, and Shell renders the nombre from /auth/me", async () => {
    fetchMock.mockImplementation(async (request: Request) => {
      if (request.url.endsWith("/auth/login") && request.method === "POST") {
        return jsonResponse({ access_token: "token-123", token_type: "bearer" });
      }
      if (request.url.endsWith("/auth/me") && request.method === "GET") {
        return jsonResponse({ id: 1, nombre: "Felipe Test", login: "felipe" });
      }
      throw new Error(`Unhandled fetch in test: ${request.method} ${request.url}`);
    });

    render(<App />);
    const user = userEvent.setup();

    expect(screen.getByRole("button", { name: /ingresar/i })).toBeInTheDocument();

    await user.type(screen.getByLabelText("Usuario"), "felipe");
    await user.type(screen.getByLabelText("Contraseña"), "secreto");
    await user.click(screen.getByRole("button", { name: /ingresar/i }));

    await waitFor(() => {
      expect(localStorage.getItem("redcredit_token")).toBe("token-123");
    });

    // Gate swapped Login for Shell (no client-side router — AD-13).
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: /ingresar/i })).not.toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByTestId("usuario-nombre")).toHaveTextContent("Felipe Test");
    });
  });
});
