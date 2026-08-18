from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext


def _fecha_limite(fecha_vencimiento: date, dias_gracia: int) -> date:
    if dias_gracia < 0:
        raise ValueError("dias_gracia no puede ser negativo")
    return fecha_vencimiento + timedelta(days=dias_gracia)


def esta_atrasada(fecha_vencimiento: date, dias_gracia: int, fecha_actual: date) -> bool:
    """FR-13: una cuota está atrasada solo cuando `fecha_actual` excede
    *estrictamente* `fecha_vencimiento + dias_gracia` -- el día límite en sí
    todavía cuenta como dentro del período de gracia (boundary inclusivo).
    """
    return fecha_actual > _fecha_limite(fecha_vencimiento, dias_gracia)


def calcular_mora_acumulada(
    monto_pendiente: Decimal,
    pct_mora: Decimal,
    fecha_vencimiento: date,
    dias_gracia: int,
    fecha_actual: date,
) -> Decimal:
    """Mora lineal (simple, no compuesta): monto_pendiente x (pct_mora / 100)
    x días_de_atraso -- una multiplicación directa, nunca interés día-sobre-día
    acumulándose sobre un saldo creciente.

    `monto_pendiente` es un parámetro, no derivado aquí -- Story 6 pasará el
    saldo real restante tras pagos parciales; esta función todavía no conoce
    `Pago`.

    Retorna Decimal("0.00") de inmediato cuando la cuota no está atrasada,
    sin hacer la multiplicación.
    """
    if monto_pendiente < 0:
        raise ValueError("monto_pendiente no puede ser negativo")
    if pct_mora < 0:
        raise ValueError("pct_mora no puede ser negativo")

    limite = _fecha_limite(fecha_vencimiento, dias_gracia)
    if fecha_actual <= limite:
        return Decimal("0.00")

    dias_atraso = (fecha_actual - limite).days

    # Precisión fijada explícitamente, no heredada del contexto Decimal ambiente
    # -- mismo motivo que calculo_cuota.py (Historia 4): SM-1 no puede depender
    # de qué otro código corrió antes y pudo haber cambiado el contexto global.
    with localcontext() as ctx:
        ctx.prec = 28
        mora = monto_pendiente * (pct_mora / Decimal(100)) * dias_atraso

    return mora.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
