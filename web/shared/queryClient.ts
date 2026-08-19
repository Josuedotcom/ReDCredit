import { QueryClient } from "@tanstack/react-query";

/**
 * TanStack Query is the sole server-state tool in `web/` (AD-9). No feature
 * declares its own `fetch` + `useState`.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000,
    },
  },
});

/**
 * Query-key taxonomy (AD-9): entity-first, hierarchical, one canonical
 * prefix per domain entity, documented here so every feature (regardless of
 * who owns it) reads and invalidates under the same key. A mutation that
 * writes an entity always invalidates its canonical prefix — never only the
 * queries its own feature happens to know about.
 *
 * Convention: `[entity, id, ...]` for a single record, `[entities, "list",
 * params]` for a collection. Add new entities here as later stories need
 * them — never invent a parallel prefix inside a feature folder.
 */
export const queryKeys = {
  usuario: {
    me: () => ["usuario", "me"] as const,
  },
  cliente: {
    detail: (id: number) => ["cliente", id] as const,
    list: (params?: Record<string, unknown>) => ["clientes", "list", params] as const,
  },
  credito: {
    detail: (id: number) => ["credito", id] as const,
    list: (params?: Record<string, unknown>) => ["creditos", "list", params] as const,
  },
  pago: {
    list: (creditoId: number) => ["pagos", "list", creditoId] as const,
  },
  extracto: {
    generar: (creditoId: number, formato: string) => ["extracto", creditoId, formato] as const,
    historial: (creditoId: number) => ["extractos", "historial", creditoId] as const,
  },
  configuracionComision: {
    vigente: () => ["configuracion-comision", "vigente"] as const,
  },
  tablero: {
    kpis: () => ["tablero", "kpis"] as const,
    // `dias` omitted (the common case — Home relies on the backend's own
    // default) never appends an `undefined` segment to the key, keeping it
    // identical to a plain list key; passed explicitly (a future non-default
    // window) it's included so that window gets its own cache entry.
    proximasCuotas: (dias?: number) =>
      dias === undefined
        ? (["tablero", "proximas-cuotas"] as const)
        : (["tablero", "proximas-cuotas", dias] as const),
  },
} as const;
