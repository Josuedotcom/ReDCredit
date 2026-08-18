from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class ExtractoGenerado:
    """Snapshot congelado de un Extracto (statement) generado para un Credito
    (Historia 8, FR-18/FR-20/AD-4) -- los 4 campos `snapshot_*` se calculan
    UNA sola vez al generarse y nunca se re-derivan: leer el Historial más
    tarde jamás recalcula, incluso si el Credito recibió nuevos Pagos desde
    entonces (Boundaries & Constraints).

    No es parte del agregado Credito (AD-4) -- entidad ligera, su propio
    repositorio/puerto, sin requisito de atomicidad con las escrituras de
    Credito/Pago.

    `id` en una instancia todavía no persistida es un placeholder (0) --
    mismo patrón que Credito.id/Pago.id. `fecha_generacion` es un placeholder
    (datetime.min) antes de persistir; el valor real lo asigna la base de
    datos (server_default), igual que Credito.creado_en.
    """

    id: int
    credito_id: int
    formato: str
    fecha_generacion: datetime
    snapshot_saldo: Decimal
    snapshot_cuotas_pagadas: int
    # 4to campo frozen más allá de los 3 que nombra AD-4 (snapshot_saldo,
    # snapshot_cuotas_pagadas, snapshot_proximo_vencimiento) -- FR-18 exige
    # mostrar "cuotas pagadas/pendientes" (ambas), y Credito.cuotas (el
    # conteo original) deja de ser confiable para derivar "pendientes" tras
    # un abono a capital (Historia 6) que elimina cuotas finales. Ver Design
    # Notes de la Historia 8.
    snapshot_cuotas_pendientes: int
    snapshot_proximo_vencimiento: date | None
