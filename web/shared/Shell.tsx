import { useState } from "react";

import { Home } from "@/home/Home";
import { Tablero } from "@/tablero/Tablero";
import { useMe, useLogout } from "@/shared/auth";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";

/**
 * The 7-tab information architecture (EXPERIENCE.md). Home (Historia 11)
 * and Tablero (Historia 12) are the real (non-stub) tabs so far — the other
 * 5 remain disabled stubs exactly as Historia 10 left them, shipping in
 * later stories. Active-tab selection state belongs here (AD-13: shell
 * owns it, no feature declares its own).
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

type TabId = (typeof TABS)[number]["id"];

/** Home and Tablero are wired up today (Historias 11, 12) — every other tab stays a disabled stub. */
const ENABLED_TABS: ReadonlySet<TabId> = new Set(["home", "tablero"]);

/**
 * The persistent app shell (AD-13): nav rail, global `+` button, and global
 * search live here — `web/shared/` owns this chrome, not any feature.
 * `/auth/me` (via `useMe`) supplies `nombre` for display since the JWT
 * payload only carries `usuario_id`.
 */
export function Shell() {
  const me = useMe();
  const logout = useLogout();
  const [activeTab, setActiveTab] = useState<TabId>("home");

  return (
    <div className="flex min-h-screen">
      <nav
        aria-label="Navegación principal"
        role="tablist"
        className="flex w-48 shrink-0 flex-col gap-1 bg-nav-bg p-3"
      >
        <p className="text-heading px-2 pb-4 text-tab-active-text">ReDCredit</p>
        {TABS.map((tab) => {
          const enabled = ENABLED_TABS.has(tab.id);
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={isActive}
              disabled={!enabled}
              title={enabled ? undefined : "Disponible en una próxima entrega"}
              onClick={enabled ? () => setActiveTab(tab.id) : undefined}
              className={`rounded-sm px-3 py-2 text-left text-label text-tab-active-text disabled:cursor-not-allowed disabled:opacity-60 ${
                isActive ? "bg-tab-active-bg text-tab-active-text" : ""
              }`}
            >
              {tab.label}
            </button>
          );
        })}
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
          {activeTab === "home" ? <Home /> : activeTab === "tablero" ? <Tablero /> : null}
        </main>
      </div>
    </div>
  );
}
