from datetime import date, datetime, timedelta
from decimal import Decimal

from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.services.tablero import DetalleCredito, calcular_filas_proximas_cuotas, calcular_kpis

HOY = date(2026, 8, 18)

_TODOS_LOS_ESTADOS_EN_CERO = {"ACTIVO": 0, "ATRASADO": 0, "TERMINADO": 0, "REFINANCIADO": 0, "INACTIVO": 0}


def _credito(
    id: int,
    estado: str,
    *,
    fecha_credito: date = date(2026, 8, 1),
    monto_prestado: Decimal = Decimal("10000.00"),
    valor_cuota: Decimal = Decimal("3500.00"),
    cuotas: int = 3,
    dias_gracia: int = 5,
    pct_mora: Decimal = Decimal("1.00"),
) -> Credito:
    return Credito(
        id=id,
        cliente_id=1,
        fecha_credito=fecha_credito,
        modalidad="Mensual",
        monto_prestado=monto_prestado,
        tasa_interes=Decimal("3.00"),
        tasa_cobros_admin=Decimal("2.00"),
        cuotas=cuotas,
        valor_cuota=valor_cuota,
        pct_mora=pct_mora,
        dias_gracia=dias_gracia,
        estado=estado,
        credito_anterior_id=None,
        pct_seguro_aplicado=Decimal("3.00"),
        pct_gestion_cupo_aplicado=Decimal("58.00"),
        pct_gestion_admin_aplicado=Decimal("39.00"),
        creado_por_usuario_id=1,
        creado_en=datetime.min,
    )


def _cuota(
    id: int, credito_id: int, numero_cuota: int, fecha_vencimiento: date, monto_esperado: Decimal = Decimal("3500.00")
) -> CuotaProgramada:
    return CuotaProgramada(
        id=id,
        credito_id=credito_id,
        numero_cuota=numero_cuota,
        fecha_vencimiento=fecha_vencimiento,
        monto_esperado=monto_esperado,
    )


def _pago(id: int, cuota_id: int, credito_id: int, monto_cuota: Decimal) -> Pago:
    return Pago(
        id=id,
        credito_id=credito_id,
        cuota_programada_id=cuota_id,
        fecha_abono=HOY,
        monto_total=monto_cuota,
        monto_mora_aplicado=Decimal("0.00"),
        monto_cuota_aplicado=monto_cuota,
        monto_capital_aplicado=Decimal("0.00"),
        usuario_id=1,
    )


# --- Portafolio vacío (I/O Matrix) ---


def test_portafolio_vacio_todos_los_kpis_en_cero_sin_division_por_cero():
    kpis = calcular_kpis([], HOY)

    assert kpis.cartera_activa == Decimal("0.00")
    assert kpis.cartera_en_mora_monto == Decimal("0.00")
    assert kpis.cartera_en_mora_pct == Decimal("0.00")
    assert kpis.dias_promedio_atraso == Decimal("0.00")
    assert kpis.proximos_vencimientos_7_dias == 0
    assert kpis.proximos_vencimientos_30_dias == 0
    assert kpis.ganancias_mes_actual == Decimal("0.00")
    assert kpis.ganancias_acumulado == Decimal("0.00")
    assert kpis.desembolsado_mes_actual == Decimal("0.00")
    assert kpis.tasa_recuperacion == Decimal("0.00")
    assert kpis.creditos_por_estado == _TODOS_LOS_ESTADOS_EN_CERO


# --- Cartera activa mixta (I/O Matrix) ---


def test_cartera_activa_suma_solo_saldo_de_activo_y_atrasado():
    activo = _credito(1, "ACTIVO")
    cuota_activo = _cuota(1, 1, 1, HOY + timedelta(days=60))  # lejos de vencer
    atrasado = _credito(2, "ATRASADO")
    cuota_atrasado = _cuota(2, 2, 1, HOY - timedelta(days=30))  # muy vencida
    terminado = _credito(3, "TERMINADO")
    cuota_terminado = _cuota(3, 3, 1, HOY - timedelta(days=90))
    pago_terminado = _pago(1, 3, 3, Decimal("3500.00"))  # cubre la única cuota

    detalles = [
        DetalleCredito(activo, [cuota_activo], []),
        DetalleCredito(atrasado, [cuota_atrasado], []),
        DetalleCredito(terminado, [cuota_terminado], [pago_terminado]),
    ]

    kpis = calcular_kpis(detalles, HOY)

    # 3500 (activo) + 3500 (atrasado) -- TERMINADO (saldo cero) no contribuye.
    assert kpis.cartera_activa == Decimal("7000.00")


# --- `estado` en DB desactualizado (I/O Matrix + Acceptance Criteria) ---


def test_estado_guardado_activo_pero_cuota_vencida_se_cuenta_como_atrasado_en_vivo():
    # Credito.estado="ACTIVO" en la DB, pero su única cuota ya superó el
    # límite de gracia -- calcular_kpis nunca debe confiar en el valor
    # guardado para los 3 estados automáticos.
    credito = _credito(1, "ACTIVO", dias_gracia=5)
    cuota = _cuota(1, 1, 1, HOY - timedelta(days=10))  # límite de gracia: HOY-5, ya superado

    kpis = calcular_kpis([DetalleCredito(credito, [cuota], [])], HOY)

    assert kpis.creditos_por_estado["ATRASADO"] == 1
    assert kpis.creditos_por_estado["ACTIVO"] == 0
    assert kpis.cartera_en_mora_monto == Decimal("3500.00")
    assert kpis.cartera_activa == Decimal("3500.00")


# --- REFINANCIADO/INACTIVO respetados (I/O Matrix + Acceptance Criteria) ---


def test_refinanciado_se_respeta_tal_cual_y_se_excluye_de_cartera_activa():
    credito = _credito(1, "REFINANCIADO", monto_prestado=Decimal("5000.00"))
    pago = _pago(1, 1, 1, Decimal("1000.00"))  # cuenta para tasa_recuperacion, no para cartera

    kpis = calcular_kpis([DetalleCredito(credito, [], [pago])], HOY)

    assert kpis.creditos_por_estado["REFINANCIADO"] == 1
    assert kpis.cartera_activa == Decimal("0.00")
    assert kpis.cartera_en_mora_monto == Decimal("0.00")
    assert kpis.proximos_vencimientos_7_dias == 0
    assert kpis.proximos_vencimientos_30_dias == 0
    # Pero sigue contando para tasa_recuperacion (all-time, sin importar estado).
    assert kpis.tasa_recuperacion == Decimal("0.20")  # 1000 / 5000


def test_inactivo_se_respeta_tal_cual_y_se_excluye_de_cartera_activa():
    credito = _credito(1, "INACTIVO")

    kpis = calcular_kpis([DetalleCredito(credito, [], [])], HOY)

    assert kpis.creditos_por_estado["INACTIVO"] == 1
    assert kpis.cartera_activa == Decimal("0.00")


# --- Próximos vencimientos (I/O Matrix) ---


def test_cuota_que_vence_en_5_dias_cuenta_en_ventana_de_7_y_de_30():
    credito = _credito(1, "ACTIVO")
    cuota = _cuota(1, 1, 1, HOY + timedelta(days=5))

    kpis = calcular_kpis([DetalleCredito(credito, [cuota], [])], HOY)

    assert kpis.proximos_vencimientos_7_dias == 1
    assert kpis.proximos_vencimientos_30_dias == 1


def test_cuota_que_vence_en_15_dias_cuenta_solo_en_ventana_de_30():
    credito = _credito(1, "ACTIVO")
    cuota = _cuota(1, 1, 1, HOY + timedelta(days=15))

    kpis = calcular_kpis([DetalleCredito(credito, [cuota], [])], HOY)

    assert kpis.proximos_vencimientos_7_dias == 0
    assert kpis.proximos_vencimientos_30_dias == 1


def test_cuota_que_vence_despues_de_30_dias_no_cuenta_en_ninguna_ventana():
    credito = _credito(1, "ACTIVO")
    cuota = _cuota(1, 1, 1, HOY + timedelta(days=45))

    kpis = calcular_kpis([DetalleCredito(credito, [cuota], [])], HOY)

    assert kpis.proximos_vencimientos_7_dias == 0
    assert kpis.proximos_vencimientos_30_dias == 0


def test_cuota_ya_atrasada_no_cuenta_como_proximo_vencimiento():
    credito = _credito(1, "ATRASADO", dias_gracia=5)
    cuota = _cuota(1, 1, 1, HOY - timedelta(days=10))

    kpis = calcular_kpis([DetalleCredito(credito, [cuota], [])], HOY)

    assert kpis.proximos_vencimientos_7_dias == 0
    assert kpis.proximos_vencimientos_30_dias == 0


# --- Ganancias por mes vs acumulado (I/O Matrix + Acceptance Criteria) ---


def test_ganancias_mes_actual_solo_suma_creditos_del_mes_en_curso():
    del_mes = _credito(
        1, "ACTIVO", fecha_credito=date(2026, 8, 5), monto_prestado=Decimal("10000.00"), valor_cuota=Decimal("3600.00"), cuotas=3
    )
    de_otro_mes = _credito(
        2, "ACTIVO", fecha_credito=date(2026, 7, 5), monto_prestado=Decimal("10000.00"), valor_cuota=Decimal("3700.00"), cuotas=3
    )

    kpis = calcular_kpis(
        [DetalleCredito(del_mes, [], []), DetalleCredito(de_otro_mes, [], [])], HOY
    )

    # ganancia = valor_cuota * cuotas - monto_prestado
    ganancia_del_mes = Decimal("3600.00") * 3 - Decimal("10000.00")  # 800.00
    ganancia_otro_mes = Decimal("3700.00") * 3 - Decimal("10000.00")  # 1100.00

    assert kpis.ganancias_mes_actual == ganancia_del_mes
    assert kpis.ganancias_acumulado == ganancia_del_mes + ganancia_otro_mes


def test_ganancias_y_desembolsado_cuentan_creditos_no_activos_del_mes_en_curso():
    # REFINANCIADO/TERMINADO se excluyen de cartera activa/mora, pero
    # ganancias/desembolsado son sobre TODO Credito sin importar su estado
    # (Boundaries & Constraints: "cuenta sin importar el estado_efectivo") --
    # el capital salió y la ganancia se reconoció al originar, sin importar
    # qué le pasó al Credito después.
    refinanciado = _credito(
        1, "REFINANCIADO", fecha_credito=date(2026, 8, 3), monto_prestado=Decimal("10000.00"), valor_cuota=Decimal("3600.00"), cuotas=3
    )
    terminado = _credito(
        2, "TERMINADO", fecha_credito=date(2026, 8, 10), monto_prestado=Decimal("5000.00"), valor_cuota=Decimal("1800.00"), cuotas=3
    )

    kpis = calcular_kpis(
        [DetalleCredito(refinanciado, [], []), DetalleCredito(terminado, [], [])], HOY
    )

    ganancia_refinanciado = Decimal("3600.00") * 3 - Decimal("10000.00")  # 800.00
    ganancia_terminado = Decimal("1800.00") * 3 - Decimal("5000.00")  # 400.00
    assert kpis.ganancias_mes_actual == ganancia_refinanciado + ganancia_terminado
    assert kpis.ganancias_acumulado == ganancia_refinanciado + ganancia_terminado
    assert kpis.desembolsado_mes_actual == Decimal("10000.00") + Decimal("5000.00")


def test_ganancia_negativa_se_suma_y_serializa_como_perdida():
    # tasa_acumulada baja + monto_prestado alto puede dejar valor_cuota*cuotas
    # por debajo de monto_prestado -- ganancias_* debe reflejar la pérdida tal
    # cual, nunca clamped a 0 ni con signo perdido.
    credito = _credito(1, "ACTIVO", monto_prestado=Decimal("10000.00"), valor_cuota=Decimal("3000.00"), cuotas=3)

    kpis = calcular_kpis([DetalleCredito(credito, [], [])], HOY)

    assert kpis.ganancias_mes_actual == Decimal("-1000.00")  # 3000*3 - 10000
    assert kpis.ganancias_acumulado == Decimal("-1000.00")


def test_desembolsado_mes_actual_solo_cuenta_creditos_del_mes_en_curso():
    del_mes = _credito(1, "ACTIVO", fecha_credito=date(2026, 8, 5), monto_prestado=Decimal("10000.00"))
    de_otro_mes = _credito(2, "ACTIVO", fecha_credito=date(2026, 7, 5), monto_prestado=Decimal("20000.00"))

    kpis = calcular_kpis(
        [DetalleCredito(del_mes, [], []), DetalleCredito(de_otro_mes, [], [])], HOY
    )

    assert kpis.desembolsado_mes_actual == Decimal("10000.00")


# --- Tasa de recuperación (Boundaries & Constraints) ---


def test_tasa_recuperacion_es_pagado_entre_prestado_acumulado_sin_importar_periodo():
    credito_1 = _credito(1, "ACTIVO", fecha_credito=date(2025, 1, 1), monto_prestado=Decimal("10000.00"))
    cuota_1 = _cuota(1, 1, 1, HOY + timedelta(days=60))
    pago_1 = _pago(1, 1, 1, Decimal("2000.00"))
    credito_2 = _credito(2, "TERMINADO", fecha_credito=date(2026, 8, 1), monto_prestado=Decimal("10000.00"))
    cuota_2 = _cuota(2, 2, 1, HOY - timedelta(days=1), monto_esperado=Decimal("0.00"))
    pago_2 = _pago(2, 2, 2, Decimal("3000.00"))

    kpis = calcular_kpis(
        [DetalleCredito(credito_1, [cuota_1], [pago_1]), DetalleCredito(credito_2, [cuota_2], [pago_2])], HOY
    )

    # (2000 + 3000) / (10000 + 10000) = 0.25
    assert kpis.tasa_recuperacion == Decimal("0.25")


# --- Cartera en mora: monto, % y guard de denominador cero ---


def test_cartera_en_mora_pct_es_mora_monto_entre_cartera_activa():
    activo = _credito(1, "ACTIVO")
    cuota_activo = _cuota(1, 1, 1, HOY + timedelta(days=60), monto_esperado=Decimal("3000.00"))
    atrasado = _credito(2, "ATRASADO")
    cuota_atrasado = _cuota(2, 2, 1, HOY - timedelta(days=10), monto_esperado=Decimal("1000.00"))

    kpis = calcular_kpis(
        [DetalleCredito(activo, [cuota_activo], []), DetalleCredito(atrasado, [cuota_atrasado], [])], HOY
    )

    assert kpis.cartera_activa == Decimal("4000.00")
    assert kpis.cartera_en_mora_monto == Decimal("1000.00")
    assert kpis.cartera_en_mora_pct == Decimal("25.00")  # 1000 / 4000 * 100


def test_cartera_en_mora_pct_con_cartera_activa_en_cero_devuelve_cero():
    # Único Credito del portafolio ya TERMINADO -- ni cartera_activa ni
    # cartera_en_mora_monto tienen de dónde salir, el guard evita 0/0.
    terminado = _credito(1, "TERMINADO")
    cuota = _cuota(1, 1, 1, HOY - timedelta(days=90))
    pago = _pago(1, 1, 1, Decimal("3500.00"))

    kpis = calcular_kpis([DetalleCredito(terminado, [cuota], [pago])], HOY)

    assert kpis.cartera_activa == Decimal("0.00")
    assert kpis.cartera_en_mora_pct == Decimal("0.00")


# --- Días promedio de atraso (Boundaries & Constraints) ---


def test_dias_promedio_atraso_usa_la_definicion_exacta_de_dias_atraso():
    # limite_gracia = fecha_vencimiento + dias_gracia; dias_atraso =
    # (fecha_actual - limite_gracia).days -- misma fórmula que
    # calcular_mora_acumulada (Historia 5).
    credito = _credito(1, "ATRASADO", dias_gracia=5)
    cuota = _cuota(1, 1, 1, HOY - timedelta(days=10))  # limite_gracia = HOY-5

    kpis = calcular_kpis([DetalleCredito(credito, [cuota], [])], HOY)

    assert kpis.dias_promedio_atraso == Decimal("5.00")


def test_dias_promedio_atraso_promedia_sobre_creditos_atrasados_no_sobre_cuotas():
    credito_a = _credito(1, "ATRASADO", dias_gracia=5)
    cuota_a = _cuota(1, 1, 1, HOY - timedelta(days=10))  # dias_atraso = 5
    credito_b = _credito(2, "ATRASADO", dias_gracia=0)
    cuota_b = _cuota(2, 2, 1, HOY - timedelta(days=20))  # dias_atraso = 20

    kpis = calcular_kpis(
        [DetalleCredito(credito_a, [cuota_a], []), DetalleCredito(credito_b, [cuota_b], [])], HOY
    )

    assert kpis.dias_promedio_atraso == Decimal("12.50")  # (5 + 20) / 2


def test_dias_promedio_atraso_cuenta_una_vez_por_credito_no_por_cada_cuota_atrasada():
    # Credito con 2 cuotas impagas consecutivas, ambas ya vencidas -- solo la
    # de cuota_actual (la primera con saldo pendiente) debe pesar en el
    # promedio, igual que la mora solo se acumula sobre cuota_actual
    # (Historias 5/6). Sumar las 2 infla el promedio para este Credito frente
    # a uno con un solo impago.
    credito_multiple = _credito(1, "ATRASADO", dias_gracia=0, cuotas=3)
    cuota_1 = _cuota(1, 1, 1, HOY - timedelta(days=10))  # dias_atraso = 10 (cuota_actual)
    cuota_2 = _cuota(2, 1, 2, HOY - timedelta(days=5))  # también vencida, pero en cola detrás de cuota_1
    credito_simple = _credito(2, "ATRASADO", dias_gracia=0)
    cuota_simple = _cuota(3, 2, 1, HOY - timedelta(days=10))  # dias_atraso = 10

    kpis = calcular_kpis(
        [
            DetalleCredito(credito_multiple, [cuota_1, cuota_2], []),
            DetalleCredito(credito_simple, [cuota_simple], []),
        ],
        HOY,
    )

    # (10 de credito_multiple, contado UNA sola vez + 10 de credito_simple) / 2
    # créditos -- nunca (10 + 5 + 10) / 3 cuotas.
    assert kpis.dias_promedio_atraso == Decimal("10.00")


# --- Historia 11: calcular_filas_proximas_cuotas ---


def test_filas_proximas_cuotas_portafolio_vacio_devuelve_lista_vacia():
    assert calcular_filas_proximas_cuotas([], HOY) == []


def test_fila_atrasada_usa_cuota_actual_y_nunca_aparece_tambien_como_proxima():
    # Mismo escenario que test_cuota_ya_atrasada_no_cuenta_como_proximo_vencimiento
    # en calcular_kpis -- acá se verifica sobre las filas reales: debe existir
    # exactamente una fila, marcada atrasada=True, nunca una segunda fila
    # próxima para la misma cuota.
    #
    # `pagos=[]` acá: monto_esperado == saldo pendiente numéricamente porque
    # no hay nada abonado, así que esta prueba NO distingue "valor de cara"
    # de "saldo pendiente" -- ese caso (pago parcial reduciendo lo que se
    # muestra) lo cubre test_fila_atrasada_usa_saldo_pendiente_no_monto_esperado_original.
    credito = _credito(1, "ATRASADO", dias_gracia=5, cuotas=1)
    cuota = _cuota(1, 1, 1, HOY - timedelta(days=10), monto_esperado=Decimal("3500.00"))  # limite_gracia = HOY-5

    filas = calcular_filas_proximas_cuotas([DetalleCredito(credito, [cuota], [])], HOY)

    assert len(filas) == 1
    fila = filas[0]
    assert fila.atrasada is True
    assert fila.credito_id == 1
    assert fila.cliente_id == 1
    assert fila.numero_cuota == 1
    assert fila.cuotas_total == 1
    assert fila.monto_esperado == Decimal("3500.00")  # == saldo pendiente, pagos vacío
    assert fila.dias == 5  # (HOY - (HOY-10 + 5)).days


def test_fila_atrasada_usa_saldo_pendiente_no_monto_esperado_original():
    # Regresión: monto_esperado debe reflejar lo que TODAVÍA se debe (saldo
    # pendiente tras pagos aplicados), nunca el valor de cara original de la
    # cuota -- mostrar el monto completo de una cuota parcialmente pagada
    # llevaría a un operador a cobrarle de más a un cliente al día con un
    # abono parcial (cero errores de cálculo).
    credito = _credito(1, "ATRASADO", dias_gracia=5, cuotas=1)
    cuota = _cuota(1, 1, 1, HOY - timedelta(days=10), monto_esperado=Decimal("610000.00"))
    pago_parcial = _pago(1, 1, 1, Decimal("200000.00"))

    filas = calcular_filas_proximas_cuotas([DetalleCredito(credito, [cuota], [pago_parcial])], HOY)

    assert len(filas) == 1
    fila = filas[0]
    assert fila.atrasada is True
    assert fila.monto_esperado == Decimal("410000.00")  # 610000.00 - 200000.00, nunca 610000.00


def test_fila_proxima_reporta_dias_hasta_vencimiento():
    credito = _credito(1, "ACTIVO", cuotas=5)
    cuota = _cuota(1, 1, 3, HOY + timedelta(days=3), monto_esperado=Decimal("420000.00"))

    filas = calcular_filas_proximas_cuotas([DetalleCredito(credito, [cuota], [])], HOY)

    assert len(filas) == 1
    fila = filas[0]
    assert fila.atrasada is False
    assert fila.numero_cuota == 3
    assert fila.cuotas_total == 5
    assert fila.dias == 3


def test_cuota_fuera_de_la_ventana_no_produce_fila():
    credito = _credito(1, "ACTIVO")
    cuota = _cuota(1, 1, 1, HOY + timedelta(days=15))

    filas = calcular_filas_proximas_cuotas([DetalleCredito(credito, [cuota], [])], HOY)

    assert filas == []


def test_ventana_es_parametrizable_para_cubrir_dias_distintos_de_7():
    credito = _credito(1, "ACTIVO")
    cuota = _cuota(1, 1, 1, HOY + timedelta(days=15))

    filas = calcular_filas_proximas_cuotas([DetalleCredito(credito, [cuota], [])], HOY, dias_ventana=30)

    assert len(filas) == 1
    assert filas[0].dias == 15


def test_refinanciado_e_inactivo_nunca_producen_filas():
    refinanciado = _credito(1, "REFINANCIADO")
    inactivo = _credito(2, "INACTIVO")

    filas = calcular_filas_proximas_cuotas(
        [DetalleCredito(refinanciado, [], []), DetalleCredito(inactivo, [], [])], HOY
    )

    assert filas == []


def test_mezcla_de_atrasada_y_proxima_nunca_se_solapan():
    atrasado = _credito(1, "ATRASADO", dias_gracia=5, cuotas=1)
    cuota_atrasada = _cuota(1, 1, 1, HOY - timedelta(days=10), monto_esperado=Decimal("610000.00"))
    proximo = _credito(2, "ACTIVO", cuotas=1)
    cuota_proxima = _cuota(2, 2, 1, HOY + timedelta(days=3), monto_esperado=Decimal("350000.00"))

    filas = calcular_filas_proximas_cuotas(
        [DetalleCredito(atrasado, [cuota_atrasada], []), DetalleCredito(proximo, [cuota_proxima], [])], HOY
    )

    assert len(filas) == 2
    atrasadas = [f for f in filas if f.atrasada]
    proximas = [f for f in filas if not f.atrasada]
    assert len(atrasadas) == 1
    assert len(proximas) == 1
    assert atrasadas[0].credito_id == 1
    assert proximas[0].credito_id == 2


def test_filas_se_ordenan_por_urgencia_atrasadas_primero_mas_atrasada_luego_proximas_mas_cercana():
    # "Lo que necesita atención hoy" (Home, EXPERIENCE.md) -- nunca el orden
    # incidental de list_all()/cronograma.
    mas_atrasado = _credito(1, "ATRASADO", dias_gracia=0, cuotas=1)
    cuota_mas_atrasada = _cuota(1, 1, 1, HOY - timedelta(days=20))  # dias=20

    menos_atrasado = _credito(2, "ATRASADO", dias_gracia=0, cuotas=1)
    cuota_menos_atrasada = _cuota(2, 2, 1, HOY - timedelta(days=5))  # dias=5

    proxima_lejana = _credito(3, "ACTIVO", cuotas=1)
    cuota_proxima_lejana = _cuota(3, 3, 1, HOY + timedelta(days=5))  # dias=5

    proxima_cercana = _credito(4, "ACTIVO", cuotas=1)
    cuota_proxima_cercana = _cuota(4, 4, 1, HOY + timedelta(days=1))  # dias=1

    filas = calcular_filas_proximas_cuotas(
        [
            # Orden de entrada deliberadamente distinto al orden esperado de
            # salida, para probar que el sort no depende del orden de `detalles`.
            DetalleCredito(proxima_lejana, [cuota_proxima_lejana], []),
            DetalleCredito(menos_atrasado, [cuota_menos_atrasada], []),
            DetalleCredito(proxima_cercana, [cuota_proxima_cercana], []),
            DetalleCredito(mas_atrasado, [cuota_mas_atrasada], []),
        ],
        HOY,
    )

    assert [f.credito_id for f in filas] == [1, 2, 4, 3]
