from decimal import Decimal

from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago

_CERO = Decimal("0.00")


def calcular_saldo_pendiente(
    cronograma: list[CuotaProgramada], pagos: list[Pago]
) -> dict[int, Decimal]:
    """Saldo pendiente de cada CuotaProgramada del Cronograma, tras restar lo ya
    aplicado por los Pago existentes (monto_cuota_aplicado + monto_capital_aplicado
    -- la mora es un cargo aparte, nunca reduce el saldo de la cuota misma).

    Extraído del closure local que existía en RegistrarPago.ejecutar (Historia 6)
    porque Historia 7 (calcular_estado_automatico) necesita la misma fórmula
    para derivar el estado automático sin duplicarla.

    Devuelve un dict keyed por cuota.id -> saldo_pendiente, en el mismo orden
    que `cronograma`.
    """
    aplicado_por_cuota: dict[int, Decimal] = {}
    for pago in pagos:
        aplicado_por_cuota[pago.cuota_programada_id] = (
            aplicado_por_cuota.get(pago.cuota_programada_id, _CERO)
            + pago.monto_cuota_aplicado
            + pago.monto_capital_aplicado
        )

    return {
        cuota.id: cuota.monto_esperado - aplicado_por_cuota.get(cuota.id, _CERO)
        for cuota in cronograma
    }
