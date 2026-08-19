import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "@/shared/apiClient";

import { Login } from "./Login";

// Mocks the generated API client (AD-10), not `fetch` directly — this
// exercises Login's own submit/error-mapping logic against the same
// {data, error} contract openapi-fetch returns, without coupling the test
// to fetch-capture timing.
vi.mock("@/shared/apiClient", () => {
  const TOKEN_KEY = "redcredit_token";
  const listeners = new Set<() => void>();
  const notify = () => listeners.forEach((listener) => listener());

  return {
    apiClient: { POST: vi.fn(), GET: vi.fn() },
    getToken: () => localStorage.getItem(TOKEN_KEY),
    setToken: (token: string) => {
      localStorage.setItem(TOKEN_KEY, token);
      notify();
    },
    clearToken: () => {
      localStorage.removeItem(TOKEN_KEY);
      notify();
    },
    subscribeToken: (listener: () => void) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
});

function renderLogin() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <Login />
    </QueryClientProvider>
  );
}

describe("Login", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.mocked(apiClient.POST).mockReset();
  });

  it("stores the JWT in localStorage on valid credentials (I/O matrix: happy login)", async () => {
    vi.mocked(apiClient.POST).mockResolvedValueOnce({
      data: { access_token: "token-123", token_type: "bearer" },
      error: undefined,
      response: new Response(),
    } as never);

    renderLogin();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Usuario"), "felipe");
    await user.type(screen.getByLabelText("Contraseña"), "secreto");
    await user.click(screen.getByRole("button", { name: /ingresar/i }));

    await waitFor(() => {
      expect(localStorage.getItem("redcredit_token")).toBe("token-123");
    });
    expect(apiClient.POST).toHaveBeenCalledWith(
      "/auth/login",
      expect.objectContaining({ body: { login: "felipe", password: "secreto" } })
    );
  });

  it("shows an inline error next to the password field and stores no token on invalid credentials (I/O matrix: wrong credentials)", async () => {
    vi.mocked(apiClient.POST).mockResolvedValueOnce({
      data: undefined,
      error: { error: { code: "credenciales_invalidas", message: "Credenciales inválidas" } },
      response: new Response(null, { status: 401 }),
    } as never);

    renderLogin();
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Usuario"), "felipe");
    await user.type(screen.getByLabelText("Contraseña"), "incorrecta");
    await user.click(screen.getByRole("button", { name: /ingresar/i }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Credenciales inválidas");
    expect(screen.getByLabelText("Contraseña")).toHaveAttribute("aria-invalid", "true");
    expect(localStorage.getItem("redcredit_token")).toBeNull();
  });
});
