import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { apiClient } from "@/shared/apiClient";

import { Tablero } from "./Tablero";

// Mocks the generated API client (AD-10), same pattern as Home.test.tsx --
// exercises Tablero's own render logic against the {data, error} contract
// openapi-fetch returns, without coupling the test to fetch timing.
vi.mock("@/shared/apiClient", () => ({
  apiClient: { GET: vi.fn(), POST: vi.fn() },
}));

function renderTablero() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <Tablero />
    </QueryClientProvider>
  );
}

const POPULATED_KPIS = {
  cartera_activa: "48750000.00",
  cartera_en_mora_monto: "3200000.00",
  cartera_en_mora_pct: "6.60",
  dias_promedio_atraso: "12.00",
  proximos_vencimientos_7_dias: 4,
  proximos_vencimientos_30_dias: 19,
  ganancias_mes_actual: "1180000.00",
  ganancias_acumulado: "9640000.00",
  creditos_por_estado: {
    ACTIVO: 42,
    ATRASADO: 6,
    TERMINADO: 28,
    REFINANCIADO: 3,
    INACTIVO: 5,
  },
  desembolsado_mes_actual: "6300000.00",
  tasa_recuperacion: "0.9420",
};

const EMPTY_KPIS = {
  cartera_activa: "0.00",
  cartera_en_mora_monto: "0.00",
  cartera_en_mora_pct: "0.00",
  dias_promedio_atraso: "0.00",
  proximos_vencimientos_7_dias: 0,
  proximos_vencimientos_30_dias: 0,
  ganancias_mes_actual: "0.00",
  ganancias_acumulado: "0.00",
  creditos_por_estado: {
    ACTIVO: 0,
    ATRASADO: 0,
    TERMINADO: 0,
    REFINANCIADO: 0,
    INACTIVO: 0,
  },
  desembolsado_mes_actual: "0.00",
  tasa_recuperacion: "0.00",
};

describe("Tablero", () => {
  it("renders all 7 KPI cards with real values, money via formatMoney, and correct accent coloring (I/O matrix: populated portfolio)", async () => {
    vi.mocked(apiClient.GET).mockResolvedValueOnce({
      data: POPULATED_KPIS,
      error: undefined,
      response: new Response(),
    } as never);

    const { container } = renderTablero();

    await waitFor(() => {
      expect(screen.getByText("$ 48.750.000,00")).toBeInTheDocument();
    });

    // Accent-bar coloring (DESIGN.md > components.kpi-card): the mora card
    // carries the danger accent class, próximos vencimientos carries the
    // warning accent class, and a non-accented card (Ganancias) carries
    // neither -- verified on the actual class list, not just by name.
    const mora = container.querySelector('[data-testid="kpi-cartera-en-mora"]');
    const proximos = container.querySelector('[data-testid="kpi-proximos-vencimientos"]');
    const ganancias = container.querySelector('[data-testid="kpi-ganancias"]');
    expect(mora).toHaveClass("border-l-danger");
    expect(mora).not.toHaveClass("border-l-warning");
    expect(proximos).toHaveClass("border-l-warning");
    expect(proximos).not.toHaveClass("border-l-danger");
    expect(ganancias).not.toHaveClass("border-l-danger");
    expect(ganancias).not.toHaveClass("border-l-warning");

    // Cartera en mora: money via formatMoney, plus the derived
    // pct/count/días sub-line built from real backend fields.
    expect(screen.getByText("$ 3.200.000,00")).toBeInTheDocument();
    expect(
      screen.getByText("6,6 % de la cartera activa · 6 créditos · 12 días de atraso en promedio")
    ).toBeInTheDocument();

    // Próximos vencimientos: plain cuota counts, never a fabricated dollar amount.
    expect(screen.getByText("4 cuotas")).toBeInTheDocument();
    expect(screen.getByText("19 cuotas")).toBeInTheDocument();

    // Ganancias: both money figures via formatMoney.
    expect(screen.getByText("$ 1.180.000,00")).toBeInTheDocument();
    expect(screen.getByText("$ 9.640.000,00")).toBeInTheDocument();

    // Créditos por estado: fixed Spanish-label order, all 5 rows present.
    expect(screen.getByText("Activos")).toBeInTheDocument();
    expect(screen.getByText("Atrasados")).toBeInTheDocument();
    expect(screen.getByText("Pagados")).toBeInTheDocument();
    expect(screen.getByText("Refinanciados")).toBeInTheDocument();
    expect(screen.getByText("Inactivos")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();

    // Desembolsado del mes: money via formatMoney, no fabricated sub-count.
    expect(screen.getByText("$ 6.300.000,00")).toBeInTheDocument();
    expect(screen.queryByText(/créditos nuevos otorgados/)).not.toBeInTheDocument();

    // Tasa de recuperación: raw ratio x100, comma-decimal display.
    expect(screen.getByText("94,2 %")).toBeInTheDocument();
  });

  it("renders all 7 cards zeroed with no special empty-state treatment (I/O matrix: empty portfolio)", async () => {
    vi.mocked(apiClient.GET).mockResolvedValueOnce({
      data: EMPTY_KPIS,
      error: undefined,
      response: new Response(),
    } as never);

    renderTablero();

    await waitFor(() => {
      expect(screen.getAllByText("$ 0,00")).toHaveLength(5);
    });

    // Cartera activa, cartera en mora, ganancias (x2), desembolsado: all
    // zeroed money via formatMoney -- no special empty-state UI, the
    // zeroed cards ARE the empty state.
    expect(
      screen.getByText("0,0 % de la cartera activa · 0 créditos · 0 días de atraso en promedio")
    ).toBeInTheDocument();
    expect(screen.getByText("0 créditos vigentes")).toBeInTheDocument();
    expect(screen.getAllByText("0 cuotas")).toHaveLength(2);
    expect(screen.getByText("0,0 %")).toBeInTheDocument();
  });

  it("shows a loading skeleton sized to the 7-card grid while the query is in flight (I/O matrix: cold load)", () => {
    vi.mocked(apiClient.GET).mockReturnValue(new Promise(() => {}) as never);

    renderTablero();

    expect(screen.getByLabelText("Cargando tablero")).toBeInTheDocument();
  });

  it("shows the connectivity error message and never the KPI grid when the query fails (EXPERIENCE.md > State Patterns > Connectivity issue)", async () => {
    vi.mocked(apiClient.GET).mockResolvedValueOnce({
      data: undefined,
      error: { error: { code: "conexion_fallida", message: "no se pudo conectar" } },
      response: new Response(undefined, { status: 500 }),
    } as never);

    renderTablero();

    expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo conectar. Intenta de nuevo.");
    expect(screen.queryByText("Cartera activa")).not.toBeInTheDocument();
  });
});
