import type { ReactNode } from "react";

import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/apiClient";
import type { ErrorEnvelope } from "@/shared/errors";
import { formatMoney } from "@/shared/money";
import { queryKeys } from "@/shared/queryClient";
import type { components } from "@/shared/api-schema";

type TableroKpis = components["schemas"]["TableroResponse"];

/**
 * `creditos_por_estado` (Boundaries & Constraints): keyed by the domain's
 * estado constants (`redcredit/domain/services/estado_credito.py` +
 * `_TODOS_LOS_ESTADOS` in `domain/services/tablero.py`), mapped here to the
 * mockup's Spanish labels in a FIXED order -- a missing key renders as 0,
 * never omitted, so the "Créditos por estado" card always shows all 5 rows.
 */
const ESTADO_ROWS = [
  { key: "ACTIVO", label: "Activos", danger: false },
  { key: "ATRASADO", label: "Atrasados", danger: true },
  { key: "TERMINADO", label: "Pagados", danger: false },
  { key: "REFINANCIADO", label: "Refinanciados", danger: false },
  { key: "INACTIVO", label: "Inactivos", danger: false },
] as const;

/**
 * `GET /tablero/` (Historia 9) via TanStack Query (AD-9, `queryKeys.tablero.kpis()`)
 * -- no ad-hoc fetch. Lives in `web/tablero/` since Tablero is the only
 * consumer of the aggregate KPI endpoint today.
 */
function useTableroKpis() {
  return useQuery({
    queryKey: queryKeys.tablero.kpis(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/tablero/");
      if (error) throw error as ErrorEnvelope;
      return data;
    },
  });
}

/**
 * `tasa_recuperacion` (raw ratio, needs x100) vs `cartera_en_mora_pct`
 * (already a percentage) -- neither is a "monto" under AD-5, so ordinary
 * `Number()`-based math is fine here (Boundaries & Constraints, Design
 * Notes). Renders with a comma decimal separator (`es-CO` convention),
 * matching the mockup's "94,2 %" / "6,6 %" style.
 */
function formatPercent(value: string, { alreadyPercent }: { alreadyPercent: boolean }): string {
  const numeric = Number(value) * (alreadyPercent ? 1 : 100);
  // A malformed/unexpected backend string must never render as the literal
  // "NaN %" -- fall back to a clear placeholder instead.
  if (Number.isNaN(numeric)) return "— %";
  return `${numeric.toFixed(1).replace(".", ",")} %`;
}

/** Same non-money treatment as the percentage fields above -- not a "monto". */
function formatDiasPromedio(value: string): string {
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return "—";
  return Math.round(numeric).toString();
}

/** Cold-load skeleton sized to the eventual 7-card grid (EXPERIENCE.md > State Patterns > "Cold load"). */
function KpiCardSkeleton() {
  return (
    <div className="space-y-2 rounded-md border border-border bg-surface p-card-padding shadow-sm">
      <div className="h-3 w-24 animate-pulse rounded-sm bg-border" />
      <div className="h-6 w-32 animate-pulse rounded-sm bg-border" />
    </div>
  );
}

function KpiCardShell({
  accent,
  testId,
  children,
}: {
  accent?: "danger" | "warning";
  testId: string;
  children: ReactNode;
}) {
  // DESIGN.md > components.kpi-card.accent-bar-width: exactly 3px --
  // arbitrary value since Tailwind's default border-width scale skips 3.
  const accentBorder =
    accent === "danger"
      ? "border-l-[3px] border-l-danger"
      : accent === "warning"
        ? "border-l-[3px] border-l-warning"
        : "border-l-[3px] border-l-transparent";

  return (
    <div
      data-testid={testId}
      className={`rounded-md border border-border bg-surface p-card-padding shadow-sm ${accentBorder}`}
    >
      {children}
    </div>
  );
}

function KpiLabel({ children }: { children: ReactNode }) {
  return <div className="mb-2 text-label text-text-secondary">{children}</div>;
}

/**
 * Tablero (Historia 12) -- the analytical deep-dive over the 7 portfolio
 * KPIs (FR-21), distinct from Home's "próximas cuotas" list
 * (EXPERIENCE.md > Information Architecture). All 7 cards are read-only.
 */
export function Tablero() {
  const { data, isPending, isError } = useTableroKpis();

  return (
    <div>
      <h2 className="text-subheading text-text-primary">Tablero de control</h2>
      <p className="mb-3.5 text-xs text-text-secondary">Vista consolidada de la cartera</p>

      {isPending ? (
        <div aria-busy="true" aria-label="Cargando tablero" className="grid grid-cols-3 gap-4">
          {Array.from({ length: 7 }).map((_, i) => (
            <KpiCardSkeleton key={i} />
          ))}
        </div>
      ) : isError ? (
        // EXPERIENCE.md > State Patterns > "Connectivity issue" -- a clear
        // message near the action attempted, never a silent failure.
        <p role="alert" className="p-4 text-label text-danger">
          No se pudo conectar. Intenta de nuevo.
        </p>
      ) : data ? (
        <TableroGrid data={data} />
      ) : null}
    </div>
  );
}

function TableroGrid({ data }: { data: TableroKpis }) {
  // "Vigentes" (Cartera activa's sub-count) and the mora card's "N créditos"
  // sub-count are both derived from `creditos_por_estado`, never fabricated:
  // `cartera_activa` sums saldo over exactly the ACTIVO+ATRASADO credits
  // (`domain/services/tablero.py::calcular_kpis`), so that same pair is the
  // "vigentes" count; `cartera_en_mora_monto` is the ATRASADO subset alone.
  const creditosVigentes =
    (data.creditos_por_estado["ACTIVO"] ?? 0) + (data.creditos_por_estado["ATRASADO"] ?? 0);
  const creditosEnMora = data.creditos_por_estado["ATRASADO"] ?? 0;

  return (
    <div className="grid grid-cols-3 gap-4">
      <KpiCardShell testId="kpi-cartera-activa">
        <KpiLabel>Cartera activa</KpiLabel>
        {/* AD-5: cartera_activa is a raw money string -- formatted only via formatMoney. */}
        <div className="text-money text-[22px] text-text-primary">{formatMoney(data.cartera_activa)}</div>
        <div className="mt-1 text-caption text-text-secondary">{creditosVigentes} créditos vigentes</div>
      </KpiCardShell>

      <KpiCardShell testId="kpi-cartera-en-mora" accent="danger">
        <KpiLabel>Cartera en mora</KpiLabel>
        <div className="text-money text-[22px] text-danger">{formatMoney(data.cartera_en_mora_monto)}</div>
        <div className="mt-1 text-caption text-text-secondary">
          {formatPercent(data.cartera_en_mora_pct, { alreadyPercent: true })} de la cartera activa ·{" "}
          {creditosEnMora} créditos · {formatDiasPromedio(data.dias_promedio_atraso)} días de atraso en
          promedio
        </div>
      </KpiCardShell>

      <KpiCardShell testId="kpi-proximos-vencimientos" accent="warning">
        <KpiLabel>Próximos vencimientos</KpiLabel>
        <div className="mt-0.5 flex gap-4">
          <div className="flex-1">
            <div className="mb-0.5 text-caption text-text-secondary">en 7 días</div>
            {/* Boundaries & Constraints: plain cuota counts, never a fabricated dollar amount. */}
            <div className="text-money text-[16px] text-text-primary">
              {data.proximos_vencimientos_7_dias} cuotas
            </div>
          </div>
          <div className="flex-1">
            <div className="mb-0.5 text-caption text-text-secondary">en 30 días</div>
            <div className="text-money text-[16px] text-text-primary">
              {data.proximos_vencimientos_30_dias} cuotas
            </div>
          </div>
        </div>
      </KpiCardShell>

      <KpiCardShell testId="kpi-ganancias">
        <KpiLabel>Ganancias</KpiLabel>
        <div className="mt-0.5 flex gap-4">
          <div className="flex-1">
            <div className="mb-0.5 text-caption text-text-secondary">este mes</div>
            <div className="text-money text-[16px] text-text-primary">
              {formatMoney(data.ganancias_mes_actual)}
            </div>
          </div>
          <div className="flex-1">
            <div className="mb-0.5 text-caption text-text-secondary">acumulado</div>
            <div className="text-money text-[16px] text-text-primary">
              {formatMoney(data.ganancias_acumulado)}
            </div>
          </div>
        </div>
      </KpiCardShell>

      <KpiCardShell testId="kpi-creditos-por-estado">
        <KpiLabel>Créditos por estado</KpiLabel>
        <div className="mt-0.5">
          {ESTADO_ROWS.map((row) => {
            const count = data.creditos_por_estado[row.key] ?? 0;
            return (
              <div key={row.key} className="flex items-center justify-between py-0.5">
                <span className="text-text-primary">{row.label}</span>
                <span
                  className={`text-money ${row.danger ? "text-danger" : "text-text-primary"}`}
                >
                  {count}
                </span>
              </div>
            );
          })}
        </div>
      </KpiCardShell>

      <KpiCardShell testId="kpi-desembolsado">
        <KpiLabel>Desembolsado del mes</KpiLabel>
        {/* Design Notes: no fabricated "N créditos nuevos" sub-line -- that
            count isn't in TableroResponse, so this card has no sub-line,
            which DESIGN.md's kpi-card token doesn't mandate on every card. */}
        <div className="text-money text-[22px] text-text-primary">
          {formatMoney(data.desembolsado_mes_actual)}
        </div>
      </KpiCardShell>

      <KpiCardShell testId="kpi-tasa-recuperacion">
        <KpiLabel>Tasa de recuperación</KpiLabel>
        <div className="text-money text-[22px] text-success">
          {formatPercent(data.tasa_recuperacion, { alreadyPercent: false })}
        </div>
        <div className="mt-1 text-caption text-text-secondary">cuotas cobradas sobre cuotas vencidas</div>
      </KpiCardShell>
    </div>
  );
}
