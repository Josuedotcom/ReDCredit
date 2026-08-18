from decimal import ROUND_HALF_UP, Decimal, localcontext


def calcular_cuota(monto: Decimal, tasa_acumulada_pct: Decimal, cuotas: int) -> Decimal:
    """Cuota fija por amortización francesa (PMT), sobre tasa_acumulada_pct =
    tasa_interes + tasa_cobros_admin combinadas (confirmado con el usuario,
    replica el comportamiento histórico del Excel legado -- ver Story 4 Intent).

    Pura, sin I/O -- es la función de la que depende SM-1 (cero discrepancias
    contra el Excel legado). tasa_acumulada_pct == 0 hace corto-circuito a una
    división simple: la fórmula PMT estándar divide entre (1 - (1+r)^-n), que
    con r=0 sería una división entre cero.

    Resultado redondeado a 2 decimales con ROUND_HALF_UP (no el ROUND_HALF_EVEN
    por defecto de Decimal.quantize) -- coincide con el redondeo "de toda la
    vida" que usa el Excel legado.
    """
    if cuotas <= 0:
        raise ValueError("cuotas debe ser mayor a cero")
    if monto <= 0:
        raise ValueError("monto debe ser mayor a cero")
    if tasa_acumulada_pct < 0:
        raise ValueError("tasa_acumulada_pct no puede ser negativa")

    # Precisión fijada explícitamente, no heredada del contexto Decimal ambiente
    # -- SM-1 (cero discrepancias) no puede depender de qué otro código corrió
    # antes y pudo haber cambiado el contexto global.
    with localcontext() as ctx:
        ctx.prec = 28
        if tasa_acumulada_pct == 0:
            cuota = monto / cuotas
        else:
            tasa = tasa_acumulada_pct / Decimal(100)
            factor = (Decimal(1) + tasa) ** (-cuotas)
            cuota = monto * tasa / (Decimal(1) - factor)

    return cuota.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
