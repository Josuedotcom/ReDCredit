from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class Pago:
    """Una fila de pago aplicada a una CuotaProgramada específica -- Story 6
    (RegistrarPago) puede producir varias filas de Pago por una sola llamada
    (mora + cascada + abono a capital), nunca una fila que mezcle cuotas.

    `monto_total` es el monto de ESTA fila (mora + cuota + capital aplicados
    aquí), no el monto que el usuario ingresó en el request -- ese puede
    repartirse entre varias filas de Pago.

    `id` en una instancia todavía no persistida es un placeholder (0) -- mismo
    patrón que Credito.id / CuotaProgramada.id.
    """

    id: int
    credito_id: int
    cuota_programada_id: int
    fecha_abono: date
    monto_total: Decimal
    monto_mora_aplicado: Decimal
    monto_cuota_aplicado: Decimal
    monto_capital_aplicado: Decimal
    # Usuario autenticado que registró el pago (FR-23) -- nunca del body.
    usuario_id: int
