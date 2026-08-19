import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { apiClient } from "@/shared/apiClient";

import { Home } from "./Home";

// Mocks the generated API client (AD-10), same pattern as Login.test.tsx --
// exercises Home's own render logic against the {data, error} contract
// openapi-fetch returns, without coupling the test to fetch timing.
vi.mock("@/shared/apiClient", () => ({
  apiClient: { GET: vi.fn(), POST: vi.fn() },
}));

function renderHome() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <Home />
    </QueryClientProvider>
  );
}

describe("Home", () => {
  it("shows the explicit empty-state message when no cuotas are due (I/O matrix: empty portfolio)", async () => {
    vi.mocked(apiClient.GET).mockResolvedValueOnce({
      data: [],
      error: undefined,
      response: new Response(),
    } as never);

    renderHome();

    expect(await screen.findByText("No hay cuotas próximas a vencer.")).toBeInTheDocument();
  });

  it("renders atrasada rows with the danger badge and próxima rows with the due label, never overlapping (I/O matrix: mixed atrasada + próxima)", async () => {
    vi.mocked(apiClient.GET).mockResolvedValueOnce({
      data: [
        {
          credito_id: 987,
          cliente_id: 1,
          cliente_nombre: "Carlos Ramírez",
          numero_cuota: 2,
          cuotas_total: 6,
          monto_esperado: "610000.00",
          fecha_vencimiento: "2026-08-14",
          atrasada: true,
          dias: 4,
        },
        {
          credito_id: 1042,
          cliente_id: 2,
          cliente_nombre: "Juan Torres",
          numero_cuota: 3,
          cuotas_total: 12,
          monto_esperado: "350000.00",
          fecha_vencimiento: "2026-08-21",
          atrasada: false,
          dias: 3,
        },
        {
          credito_id: 1108,
          cliente_id: 3,
          cliente_nombre: "Marcela Gómez",
          numero_cuota: 7,
          cuotas_total: 10,
          monto_esperado: "420000.00",
          fecha_vencimiento: "2026-08-23",
          atrasada: false,
          dias: 5,
        },
      ],
      error: undefined,
      response: new Response(),
    } as never);

    renderHome();

    await waitFor(() => {
      expect(screen.getByText("Carlos Ramírez")).toBeInTheDocument();
    });

    // Atrasada row: danger badge, never a "vence en" label for the same cuota.
    expect(screen.getByText("ATRASADO · 4 días")).toBeInTheDocument();
    expect(screen.getByText("Crédito #987 · Cuota 2 de 6")).toBeInTheDocument();
    expect(screen.getByText("$ 610.000,00")).toBeInTheDocument();

    // Próxima row within the ≤3-day warning cutoff.
    expect(screen.getByText("Juan Torres")).toBeInTheDocument();
    expect(screen.getByText("vence en 3 días")).toBeInTheDocument();

    // Próxima row past the warning cutoff (5 días > 3).
    expect(screen.getByText("Marcela Gómez")).toBeInTheDocument();
    expect(screen.getByText("vence en 5 días")).toBeInTheDocument();

    // Never double-counted: only one row per credito_id/numero_cuota pair.
    expect(screen.getAllByText(/ATRASADO/)).toHaveLength(1);
  });

  it("shows a loading skeleton sized to the list while the query is in flight (I/O matrix: cold load)", () => {
    vi.mocked(apiClient.GET).mockReturnValue(new Promise(() => {}) as never);

    renderHome();

    expect(screen.getByLabelText("Cargando próximas cuotas")).toBeInTheDocument();
  });
});
