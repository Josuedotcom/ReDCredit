import { useQuery } from "@tanstack/react-query";

import { apiClient } from "@/shared/apiClient";
import type { ErrorEnvelope } from "@/shared/errors";
import { formatMoney } from "@/shared/money";
import { queryKeys } from "@/shared/queryClient";
import type { components } from "@/shared/api-schema";

type ProximaCuota = components["schemas"]["ProximaCuotaResponse"];

/**
 * I/O Matrix's "≤3 días" cutoff for the warning-style due label — a
 * frontend-only display threshold, no backend equivalent. The 7-day window
 * itself is NOT duplicated here: the backend's own `Query(default=...)`
 * (`redcredit/adapters/api/tablero.py`, sourced from
 * `_VENTANA_CORTA_DIAS` in `domain/services/tablero.py`) is the single
 * source of truth — this call omits `dias` entirely and lets the backend
 * default apply.
 */
const DIAS_VENTANA_WARNING = 3;

/**
 * `GET /tablero/proximas-cuotas` (Historia 11) via TanStack Query (AD-9) --
 * no ad-hoc fetch. Lives in `web/home/` since Home is the only consumer
 * today; a second consumer would promote this to `web/shared/`.
 */
function useProximasCuotas() {
  return useQuery({
    queryKey: queryKeys.tablero.proximasCuotas(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/tablero/proximas-cuotas");
      if (error) throw error as ErrorEnvelope;
      return data;
    },
  });
}

/** Cold-load skeleton sized to the eventual list (EXPERIENCE.md > State Patterns > "Cold load"). */
function CuotaRowSkeleton() {
  return (
    <div className="flex items-center gap-3 border-b border-border px-3.5 py-2 last:border-b-0">
      <div className="flex-1 space-y-1.5">
        <div className="h-3.5 w-32 animate-pulse rounded-sm bg-border" />
        <div className="h-2.5 w-48 animate-pulse rounded-sm bg-border" />
      </div>
      <div className="h-3.5 w-20 shrink-0 animate-pulse rounded-sm bg-border" />
      <div className="h-3.5 w-24 shrink-0 animate-pulse rounded-sm bg-border" />
    </div>
  );
}

/** One row of the "Próximas cuotas" list (EXPERIENCE.md > Component Patterns). */
function CuotaRow({ fila }: { fila: ProximaCuota }) {
  return (
    <div className="flex items-center gap-3 border-b border-border px-3.5 py-2 last:border-b-0">
      <div className="min-w-0 flex-1">
        <p className="truncate font-semibold text-text-primary">{fila.cliente_nombre}</p>
        <p className="text-caption text-text-secondary">
          Crédito #{fila.credito_id} · Cuota {fila.numero_cuota} de {fila.cuotas_total}
        </p>
      </div>
      {/* AD-5: monto_esperado is a raw money string from the API — formatted
          only through formatMoney, never Number()/parseFloat(). */}
      <p className="text-money min-w-24 shrink-0 text-right text-text-primary">
        {formatMoney(fila.monto_esperado)}
      </p>
      {fila.atrasada ? (
        <span className="inline-flex min-w-24 shrink-0 items-center justify-center rounded-full bg-danger-bg px-2.5 py-0.5 text-caption text-danger">
          ATRASADO · {fila.dias} días
        </span>
      ) : (
        <span
          className={`min-w-24 shrink-0 text-right text-caption ${
            fila.dias <= DIAS_VENTANA_WARNING ? "text-warning" : "text-text-secondary"
          }`}
        >
          vence en {fila.dias} {fila.dias === 1 ? "día" : "días"}
        </span>
      )}
    </div>
  );
}

/**
 * Home (Historia 11) — default landing after login (EXPERIENCE.md >
 * Information Architecture). Read-only "próximas cuotas" list: an operator
 * scans it and acts (registers a payment) from it, distinct from Tablero's
 * KPI cards (EXPERIENCE.md > Component Patterns > "Próximas cuotas (list)").
 */
export function Home() {
  const { data, isPending, isError } = useProximasCuotas();

  return (
    <div>
      <h2 className="text-subheading text-text-primary">Próximas cuotas a vencer</h2>
      <p className="mb-3.5 text-xs text-text-secondary">Lo que necesita atención hoy</p>

      <div className="overflow-hidden rounded-md border border-border bg-surface shadow-sm">
        {isPending ? (
          <div aria-busy="true" aria-label="Cargando próximas cuotas">
            <CuotaRowSkeleton />
            <CuotaRowSkeleton />
            <CuotaRowSkeleton />
          </div>
        ) : isError ? (
          // EXPERIENCE.md > State Patterns > "Connectivity issue" — a clear
          // message near the action attempted, never a silent failure.
          <p role="alert" className="p-4 text-label text-danger">
            No se pudo conectar. Intenta de nuevo.
          </p>
        ) : data && data.length > 0 ? (
          data.map((fila) => (
            <CuotaRow key={`${fila.credito_id}-${fila.numero_cuota}`} fila={fila} />
          ))
        ) : (
          // EXPERIENCE.md > State Patterns > "Empty — no cuotas próximas":
          // explicit message, never a blank panel.
          <p className="p-4 text-text-secondary">No hay cuotas próximas a vencer.</p>
        )}
      </div>
    </div>
  );
}
