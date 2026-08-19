import { useMe, useLogout } from "@/shared/auth";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

/**
 * The 7-tab information architecture (EXPERIENCE.md). Every tab beyond
 * Login is out of scope for this story (Boundaries & Constraints > Never)
 * and renders as a disabled stub — Home/Tablero/etc. ship in stories 11+.
 * When a later story wires up real content, the active-tab selection state
 * belongs here (AD-13: shell owns it, no feature declares its own).
 */
const TABS = [
  { id: "home", label: "Home" },
  { id: "tablero", label: "Tablero" },
  { id: "clientes", label: "Clientes" },
  { id: "creditos", label: "Créditos" },
  { id: "pagos", label: "Pagos" },
  { id: "extractos", label: "Extractos" },
  { id: "configuracion", label: "Configuración" },
] as const;

/**
 * The persistent app shell (AD-13): nav rail, global `+` button, and global
 * search live here — `web/shared/` owns this chrome, not any feature.
 * `/auth/me` (via `useMe`) supplies `nombre` for display since the JWT
 * payload only carries `usuario_id`.
 */
export function Shell() {
  const me = useMe();
  const logout = useLogout();

  return (
    <div className="flex min-h-screen">
      <nav aria-label="Navegación principal" className="flex w-48 shrink-0 flex-col gap-1 bg-nav-bg p-3">
        <p className="text-heading px-2 pb-4 text-tab-active-text">ReDCredit</p>
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            disabled
            title="Disponible en una próxima entrega"
            className="rounded-sm px-3 py-2 text-left text-label text-tab-active-text opacity-60 disabled:cursor-not-allowed"
          >
            {tab.label}
          </button>
        ))}
      </nav>

      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-between gap-4 border-b border-border bg-surface px-6 py-3">
          <Input
            aria-label="Búsqueda global"
            placeholder="Buscar cliente o crédito (próximamente)"
            disabled
            className="max-w-sm"
          />
          <div className="flex items-center gap-3">
            <Button
              type="button"
              disabled
              title="Disponible en una próxima entrega"
              aria-label="Acción rápida"
              className="rounded-full"
            >
              +
            </Button>
            <span data-testid="usuario-nombre" className="text-label text-text-secondary">
              {me.data?.nombre ?? "..."}
            </span>
            <Button type="button" variant="secondary" size="sm" onClick={logout}>
              Salir
            </Button>
          </div>
        </header>

        <main className="flex-1 p-6">
          <p className="text-text-secondary">
            Sesión iniciada. Las pantallas operativas se incorporan en próximas historias.
          </p>
        </main>
      </div>
    </div>
  );
}
