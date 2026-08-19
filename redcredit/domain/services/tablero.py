from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext

from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.services.estado_credito import (
    ACTIVO,
    ATRASADO,
    ESTADOS_AUTOMATICOS,
    TERMINADO,
    calcular_estado_automatico,
)
from redcredit.domain.services.saldos import calcular_saldo_pendiente

_CERO = Decimal("0.00")

# Ventanas de "próximos vencimientos" (FR-21: "7/30 días") -- una cuota
# pendiente vencida DENTRO de 5 días cuenta en ambas ventanas (I/O Matrix), así
# que las dos se evalúan independientemente sobre la misma cuota, nunca
# mutuamente excluyentes.
_VENTANA_CORTA_DIAS = 7
_VENTANA_LARGA_DIAS = 30

# Todos los estados posibles de un Credito (3 automáticos + 2 manuales,
# Historia 7) -- se inicializan en 0 para que `creditos_por_estado` siempre
# tenga las 5 claves, incluso con portafolio vacío (I/O Matrix: "todos los
# KPIs en 0"), sin que el consumidor del Tablero tenga que adivinar claves
# ausentes.
_TODOS_LOS_ESTADOS = (ACTIVO, ATRASADO, TERMINADO, "REFINANCIADO", "INACTIVO")


@dataclass(frozen=True)
class DetalleCredito:
    """Un Credito ya cargado junto con lo que `calcular_kpis` necesita de él --
    Cronograma vacío para REFINANCIADO/INACTIVO es válido (su estado nunca se
    recalcula, ver ObtenerTablero en application/gestion_tablero.py), Pagos
    siempre presente (lo necesita `tasa_recuperacion`, sin importar el estado).
    """

    credito: Credito
    cronograma: list[CuotaProgramada]
    pagos: list[Pago]


@dataclass(frozen=True)
class CuotaProxima:
    """Una fila real (no solo un conteo) de la clasificación atrasada/próxima
    de Historia 9 -- Historia 11 (Home) la consume vía `calcular_filas_proximas_cuotas`
    para mostrar cuotas concretas en vez de agregados. `cliente_nombre` no vive
    acá a propósito: el dominio de Tablero no conoce Cliente (agregado
    independiente, AD-3), el join se hace en el adapter/API (Code Map)."""

    credito_id: int
    cliente_id: int
    numero_cuota: int
    cuotas_total: int
    monto_esperado: Decimal
    fecha_vencimiento: date
    atrasada: bool
    dias: int


@dataclass(frozen=True)
class KpisTablero:
    """Los 7 KPIs de FR-21. `cartera_en_mora_monto/_pct` y
    `dias_promedio_atraso` son las 3 facetas de la "cartera en mora" del FR;
    `proximos_vencimientos_*` son las 2 ventanas de una sola cifra; `ganancias_*`
    son la variante mensual + acumulada de una sola cifra -- de ahí que 7 KPIs
    del FR se traduzcan en más de 7 campos acá.
    """

    cartera_activa: Decimal
    cartera_en_mora_monto: Decimal
    cartera_en_mora_pct: Decimal
    dias_promedio_atraso: Decimal
    proximos_vencimientos_7_dias: int
    proximos_vencimientos_30_dias: int
    ganancias_mes_actual: Decimal
    ganancias_acumulado: Decimal
    creditos_por_estado: dict[str, int]
    desembolsado_mes_actual: Decimal
    tasa_recuperacion: Decimal


def _dividir(numerador: Decimal, denominador: Decimal, *, como_porcentaje: bool = False) -> Decimal:
    """División con guard de denominador cero (Boundaries & Constraints: nunca
    divide por cero, siempre 0 en ese caso) -- mismo patrón de precisión fijada
    explícitamente (ctx.prec=28) que domain/services/mora.py, porque este
    cálculo tampoco puede depender del contexto Decimal ambiente.
    """
    if denominador == 0:
        return _CERO
    with localcontext() as ctx:
        ctx.prec = 28
        resultado = numerador / denominador
        if como_porcentaje:
            resultado *= 100
    return resultado.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _cuota_actual_atrasada(
    cronograma: list[CuotaProgramada], saldos: dict[int, Decimal]
) -> CuotaProgramada | None:
    """La primera CuotaProgramada con saldo pendiente de un Credito ATRASADO --
    mismo alcance que `calcular_mora_acumulada` (Historias 5/6): la mora solo
    se acumula sobre cuota_actual, nunca sumando cada cuota atrasada del
    cronograma individualmente. Compartido por `calcular_kpis` (Historia 9) y
    `calcular_filas_proximas_cuotas` (Historia 11) para que las dos superficies
    nunca puedan divergir en qué cuenta como "la" cuota atrasada de un Credito.
    """
    return next((c for c in cronograma if saldos[c.id] > 0), None)


def _dias_atraso_cuota(cuota: CuotaProgramada, dias_gracia: int, fecha_referencia: date) -> int:
    """Días transcurridos desde que `cuota` superó su límite de gracia --
    compartido por `calcular_kpis.dias_promedio_atraso` y el campo `dias` de
    una fila atrasada en `calcular_filas_proximas_cuotas`."""
    limite_gracia = cuota.fecha_vencimiento + timedelta(days=dias_gracia)
    return (fecha_referencia - limite_gracia).days


def _dias_hasta_vencimiento_si_proxima(
    cuota: CuotaProgramada, dias_gracia: int, fecha_referencia: date, ventana_dias: int
) -> int | None:
    """Los días que faltan para que `cuota` venza, si cae dentro de
    `ventana_dias` y todavía no está atrasada -- `None` en cualquier otro caso.
    Una cuota ya atrasada (más allá de su límite de gracia) nunca cuenta como
    "próxima" (Boundaries & Constraints) -- medida sobre la fecha de
    vencimiento misma, nunca ajustada por `dias_gracia`. Compartido por
    `calcular_kpis` (conteos `proximos_vencimientos_7/30_dias`) y
    `calcular_filas_proximas_cuotas` (filas reales de Historia 11) para que
    ambas ventanas usen exactamente la misma clasificación."""
    limite_gracia_cuota = cuota.fecha_vencimiento + timedelta(days=dias_gracia)
    if (fecha_referencia - limite_gracia_cuota).days > 0:
        return None

    dias_hasta_vencimiento = (cuota.fecha_vencimiento - fecha_referencia).days
    if 0 <= dias_hasta_vencimiento <= ventana_dias:
        return dias_hasta_vencimiento
    return None


def calcular_kpis(detalles: list[DetalleCredito], fecha_referencia: date) -> KpisTablero:
    """Un solo pase sobre `detalles` que arma los 7 KPIs de FR-21 -- reutiliza
    `calcular_estado_automatico` (Historia 7), `calcular_saldo_pendiente`
    (Historia 7) y la misma definición de `dias_atraso` que
    `calcular_mora_acumulada` (Historia 5); ninguna fórmula financiera nueva
    salvo "ganancias", ya confirmada con el usuario (Boundaries & Constraints).
    """
    cartera_activa = _CERO
    cartera_en_mora_monto = _CERO
    dias_atraso_acumulados = 0
    cuotas_atrasadas_contadas = 0
    proximos_7 = 0
    proximos_30 = 0
    ganancias_mes_actual = _CERO
    ganancias_acumulado = _CERO
    desembolsado_mes_actual = _CERO
    total_pagado = _CERO
    total_prestado = _CERO
    creditos_por_estado: dict[str, int] = dict.fromkeys(_TODOS_LOS_ESTADOS, 0)

    for detalle in detalles:
        credito = detalle.credito

        # Nunca confía en el `estado` guardado para los 3 automáticos -- puede
        # estar obsoleto si ningún GET /creditos/ corrió el self-heal sobre
        # este Credito (Boundaries & Constraints, Design Notes). REFINANCIADO/
        # INACTIVO se respetan tal cual, igual que Historia 7.
        if credito.estado in ESTADOS_AUTOMATICOS:
            estado_efectivo = calcular_estado_automatico(
                detalle.cronograma, detalle.pagos, credito.dias_gracia, fecha_referencia
            )
        else:
            estado_efectivo = credito.estado

        creditos_por_estado[estado_efectivo] = creditos_por_estado.get(estado_efectivo, 0) + 1

        # tasa_recuperacion (all-time, nunca acotada al período) -- todo
        # Credito y todo Pago cuentan, sin importar el estado_efectivo.
        total_prestado += credito.monto_prestado
        total_pagado += sum((pago.monto_total for pago in detalle.pagos), _CERO)

        # ganancias = valor_cuota x cuotas - monto_prestado (Boundaries &
        # Constraints) -- depende solo del snapshot del Credito, nunca de
        # Cronograma/Pagos, y cuenta sin importar el estado_efectivo.
        ganancia_credito = credito.valor_cuota * credito.cuotas - credito.monto_prestado
        es_mes_actual = (
            credito.fecha_credito.year == fecha_referencia.year
            and credito.fecha_credito.month == fecha_referencia.month
        )
        ganancias_acumulado += ganancia_credito
        if es_mes_actual:
            ganancias_mes_actual += ganancia_credito
            # desembolsado_mes_actual es mes-a-la-fecha únicamente, sin
            # variante acumulada (Boundaries & Constraints: Never).
            desembolsado_mes_actual += credito.monto_prestado

        if estado_efectivo not in (ACTIVO, ATRASADO):
            # REFINANCIADO/INACTIVO/TERMINADO: excluidos de cartera activa/mora/
            # vencimientos (I/O Matrix) -- ya contaron arriba en
            # creditos_por_estado/ganancias/tasa_recuperacion.
            continue

        saldos = calcular_saldo_pendiente(detalle.cronograma, detalle.pagos)
        saldo_credito = sum(saldos.values(), _CERO)
        # cartera activa = capital saldo pendiente únicamente (sin mora) --
        # Boundaries & Constraints.
        cartera_activa += saldo_credito

        if estado_efectivo == ATRASADO:
            # cartera en mora = el corte ATRASADO de la cartera activa (mismo
            # cálculo de saldo, restringido a los Creditos ya en mora) --
            # subconjunto de cartera_activa por construcción, así que el % de
            # abajo siempre cae en [0, 100].
            cartera_en_mora_monto += saldo_credito

            # dias_atraso se mide UNA vez por Credito ATRASADO, sobre su
            # cuota_actual (la primera con saldo pendiente) -- nunca sumando
            # cada cuota individualmente atrasada del cronograma. Mismo
            # alcance que calcular_mora_acumulada (Historias 5/6): la mora
            # solo se acumula sobre cuota_actual, las cuotas posteriores están
            # "en cola" detrás de ella aunque su fecha ya haya pasado. Sumar
            # por cuota inflaría el promedio para un Credito con varios
            # impagos consecutivos frente a uno con un solo impago.
            cuota_actual = _cuota_actual_atrasada(detalle.cronograma, saldos)
            if cuota_actual is not None:
                dias_atraso_acumulados += _dias_atraso_cuota(cuota_actual, credito.dias_gracia, fecha_referencia)
                cuotas_atrasadas_contadas += 1

        for cuota in detalle.cronograma:
            saldo_cuota = saldos[cuota.id]
            if saldo_cuota <= 0:
                continue

            # "Próximo vencimiento" mira cada cuota pendiente individualmente
            # (a diferencia de dias_atraso arriba) -- cuáles cuotas vencen
            # pronto es una pregunta por cuota, no por Credito.
            if _dias_hasta_vencimiento_si_proxima(cuota, credito.dias_gracia, fecha_referencia, _VENTANA_CORTA_DIAS) is not None:
                proximos_7 += 1
            if _dias_hasta_vencimiento_si_proxima(cuota, credito.dias_gracia, fecha_referencia, _VENTANA_LARGA_DIAS) is not None:
                proximos_30 += 1

    return KpisTablero(
        cartera_activa=cartera_activa,
        cartera_en_mora_monto=cartera_en_mora_monto,
        cartera_en_mora_pct=_dividir(cartera_en_mora_monto, cartera_activa, como_porcentaje=True),
        dias_promedio_atraso=_dividir(Decimal(dias_atraso_acumulados), Decimal(cuotas_atrasadas_contadas)),
        proximos_vencimientos_7_dias=proximos_7,
        proximos_vencimientos_30_dias=proximos_30,
        ganancias_mes_actual=ganancias_mes_actual,
        ganancias_acumulado=ganancias_acumulado,
        creditos_por_estado=creditos_por_estado,
        desembolsado_mes_actual=desembolsado_mes_actual,
        # tasa_recuperacion: ratio puro (Boundaries & Constraints da la fórmula
        # sin x100), a diferencia de cartera_en_mora_pct que sí es un %.
        tasa_recuperacion=_dividir(total_pagado, total_prestado),
    )


def calcular_filas_proximas_cuotas(
    detalles: list[DetalleCredito], fecha_referencia: date, dias_ventana: int = _VENTANA_CORTA_DIAS
) -> list[CuotaProxima]:
    """Historia 11 (Home): filas reales de cuotas atrasadas/próximas, en vez
    de los conteos agregados de `calcular_kpis` -- reutiliza exactamente los
    mismos helpers (`_cuota_actual_atrasada`, `_dias_atraso_cuota`,
    `_dias_hasta_vencimiento_si_proxima`) que Historia 9 ya prueba, así las dos
    superficies (Tablero y Home) nunca pueden divergir en qué cuenta como
    atrasada o próxima (Boundaries & Constraints).

    Una cuota ya atrasada (más allá de su límite de gracia) aparece una única
    vez, como la fila atrasada de su Credito (vía `cuota_actual`) -- nunca
    también entre las filas próximas, mismo invariante que
    `proximos_vencimientos_*_dias` en Historia 9.
    """
    filas: list[CuotaProxima] = []

    for detalle in detalles:
        credito = detalle.credito

        if credito.estado in ESTADOS_AUTOMATICOS:
            estado_efectivo = calcular_estado_automatico(
                detalle.cronograma, detalle.pagos, credito.dias_gracia, fecha_referencia
            )
        else:
            estado_efectivo = credito.estado

        if estado_efectivo not in (ACTIVO, ATRASADO):
            # REFINANCIADO/INACTIVO/TERMINADO: mismo alcance que
            # `proximos_vencimientos_*_dias`/`cartera_en_mora_monto` en
            # calcular_kpis -- nunca aparecen en Home.
            continue

        saldos = calcular_saldo_pendiente(detalle.cronograma, detalle.pagos)

        if estado_efectivo == ATRASADO:
            cuota_actual = _cuota_actual_atrasada(detalle.cronograma, saldos)
            if cuota_actual is not None:
                filas.append(
                    CuotaProxima(
                        credito_id=credito.id,
                        cliente_id=credito.cliente_id,
                        numero_cuota=cuota_actual.numero_cuota,
                        cuotas_total=credito.cuotas,
                        # Saldo pendiente real, no el monto_esperado original --
                        # una cuota parcialmente pagada debe mostrar lo que
                        # todavía se debe, nunca el valor de cara completo
                        # (cero errores de cálculo).
                        monto_esperado=saldos[cuota_actual.id],
                        fecha_vencimiento=cuota_actual.fecha_vencimiento,
                        atrasada=True,
                        dias=_dias_atraso_cuota(cuota_actual, credito.dias_gracia, fecha_referencia),
                    )
                )

        for cuota in detalle.cronograma:
            if saldos[cuota.id] <= 0:
                continue

            dias_hasta_vencimiento = _dias_hasta_vencimiento_si_proxima(
                cuota, credito.dias_gracia, fecha_referencia, dias_ventana
            )
            if dias_hasta_vencimiento is not None:
                filas.append(
                    CuotaProxima(
                        credito_id=credito.id,
                        cliente_id=credito.cliente_id,
                        numero_cuota=cuota.numero_cuota,
                        cuotas_total=credito.cuotas,
                        # Saldo pendiente real -- mismo motivo que la fila
                        # atrasada arriba, nunca el monto_esperado original.
                        monto_esperado=saldos[cuota.id],
                        fecha_vencimiento=cuota.fecha_vencimiento,
                        atrasada=False,
                        dias=dias_hasta_vencimiento,
                    )
                )

    # "Lo que necesita atención hoy" (Home, EXPERIENCE.md) -- atrasadas
    # primero (las más atrasadas primero, dias descendente), luego próximas
    # (las que vencen antes primero, dias ascendente). Nunca el orden
    # incidental de list_all()/cronograma.
    filas.sort(key=lambda fila: (0 if fila.atrasada else 1, -fila.dias if fila.atrasada else fila.dias))

    return filas
