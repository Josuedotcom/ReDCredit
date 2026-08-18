from datetime import date
from decimal import Decimal

from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.services.mora import esta_atrasada
from redcredit.domain.services.saldos import calcular_saldo_pendiente

ACTIVO = "ACTIVO"
ATRASADO = "ATRASADO"
TERMINADO = "TERMINADO"

# El motor automático nunca produce otro valor que estos 3 (Boundaries &
# Constraints) -- REFINANCIADO/INACTIVO son exclusivamente operador-driven
# (FR-16, gestion_estados.py). Reutilizado por el llamador (RegistrarPago, el
# self-heal de GET /creditos/) para decidir si el Credito sigue "bajo control"
# del motor automático o si ya salió de él permanentemente.
ESTADOS_AUTOMATICOS = frozenset({ACTIVO, ATRASADO, TERMINADO})

_CERO = Decimal("0.00")


def calcular_estado_automatico(
    cronograma: list[CuotaProgramada],
    pagos: list[Pago],
    dias_gracia: int,
    fecha_referencia: date | None = None,
) -> str:
    """Deriva el estado automático de un Credito (Historia 7) -- nunca
    REFINANCIADO ni INACTIVO, esos son exclusivamente operador-driven (FR-16).

    Reglas (Boundaries & Constraints):
    - TERMINADO iff el saldo pendiente total (suma de todas las cuotas) es cero.
    - ATRASADO iff al menos una CuotaProgramada tiene saldo_pendiente > 0 y está
      atrasada (esta_atrasada -- misma regla que ya usa Mora, Historia 5).
    - ACTIVO en cualquier otro caso.

    `fecha_referencia` es inyectable (default None -> hoy) para poder testear
    determinísticamente, mismo patrón que fecha_credito/fecha_abono en
    Historias 4 y 6. El llamador (RegistrarPago) pasa fecha_abono para que la
    transición quede consistente con la fecha efectiva del pago, no con "hoy".
    """
    if fecha_referencia is None:
        fecha_referencia = date.today()

    saldos = calcular_saldo_pendiente(cronograma, pagos)

    total_pendiente = sum(saldos.values(), _CERO)
    if total_pendiente <= 0:
        return TERMINADO

    for cuota in cronograma:
        if saldos[cuota.id] > 0 and esta_atrasada(cuota.fecha_vencimiento, dias_gracia, fecha_referencia):
            return ATRASADO

    return ACTIVO
