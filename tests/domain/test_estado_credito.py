from datetime import date
from decimal import Decimal

from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.services.estado_credito import ACTIVO, ATRASADO, TERMINADO, calcular_estado_automatico

DIAS_GRACIA = 5

# limite_gracia de CUOTA_1 (dias_gracia=5): 2026-01-06.
CUOTA_1 = CuotaProgramada(id=1, credito_id=1, numero_cuota=1, fecha_vencimiento=date(2026, 1, 1), monto_esperado=Decimal("10000.00"))
# limite_gracia de CUOTA_2: 2026-02-06.
CUOTA_2 = CuotaProgramada(id=2, credito_id=1, numero_cuota=2, fecha_vencimiento=date(2026, 2, 1), monto_esperado=Decimal("10000.00"))


def _pago(cuota_id: int, monto_cuota: Decimal, monto_capital: Decimal = Decimal("0.00")) -> Pago:
    return Pago(
        id=1,
        credito_id=1,
        cuota_programada_id=cuota_id,
        fecha_abono=date(2026, 1, 1),
        monto_total=monto_cuota + monto_capital,
        monto_mora_aplicado=Decimal("0.00"),
        monto_cuota_aplicado=monto_cuota,
        monto_capital_aplicado=monto_capital,
        usuario_id=1,
    )


# --- ACTIVO ---


def test_sin_cuotas_atrasadas_y_con_saldo_pendiente_devuelve_activo():
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], [], DIAS_GRACIA, fecha_referencia=date(2026, 1, 1))
    assert estado == ACTIVO


def test_fecha_referencia_en_el_limite_de_gracia_exacto_devuelve_activo_no_atrasado():
    # Boundary inclusivo -- mismo criterio que esta_atrasada (Historia 5): el día
    # límite en sí todavía cuenta como dentro del período de gracia.
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], [], DIAS_GRACIA, fecha_referencia=date(2026, 1, 6))
    assert estado == ACTIVO


def test_una_cuota_cubierta_y_la_otra_no_vencida_devuelve_activo():
    pagos = [_pago(CUOTA_1.id, Decimal("10000.00"))]
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], pagos, DIAS_GRACIA, fecha_referencia=date(2026, 1, 10))
    assert estado == ACTIVO


# --- ATRASADO ---


def test_cuota_vencida_sin_cubrir_mas_alla_del_limite_de_gracia_devuelve_atrasado():
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], [], DIAS_GRACIA, fecha_referencia=date(2026, 1, 7))
    assert estado == ATRASADO


def test_una_cuota_cubierta_y_la_otra_atrasada_devuelve_atrasado():
    pagos = [_pago(CUOTA_1.id, Decimal("10000.00"))]
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], pagos, DIAS_GRACIA, fecha_referencia=date(2026, 2, 10))
    assert estado == ATRASADO


def test_cuota_con_saldo_parcial_atrasada_devuelve_atrasado():
    pagos = [_pago(CUOTA_1.id, Decimal("4000.00"))]  # 6000 pendiente, atrasado
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], pagos, DIAS_GRACIA, fecha_referencia=date(2026, 1, 20))
    assert estado == ATRASADO


# --- TERMINADO ---


def test_saldo_pendiente_total_en_cero_devuelve_terminado():
    pagos = [_pago(CUOTA_1.id, Decimal("10000.00")), _pago(CUOTA_2.id, Decimal("10000.00"))]
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], pagos, DIAS_GRACIA, fecha_referencia=date(2026, 3, 1))
    assert estado == TERMINADO


def test_saldo_pendiente_total_en_cero_devuelve_terminado_incluso_con_cuotas_vencidas_hace_tiempo():
    # TERMINADO tiene prioridad sobre ATRASADO: si el saldo total ya es cero,
    # ninguna cuota tiene saldo_pendiente > 0, así que ATRASADO no puede aplicar.
    pagos = [_pago(CUOTA_1.id, Decimal("10000.00")), _pago(CUOTA_2.id, Decimal("10000.00"))]
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], pagos, DIAS_GRACIA, fecha_referencia=date(2027, 1, 1))
    assert estado == TERMINADO


def test_abono_a_capital_que_cancela_cuotas_reduce_saldo_pendiente_a_cero():
    # Simula el efecto de un abono a capital (Historia 6): la cuota cancelada
    # ya no aparece en el Cronograma proyectado.
    pago = _pago(CUOTA_1.id, Decimal("10000.00"))
    estado = calcular_estado_automatico([CUOTA_1], [pago], DIAS_GRACIA, fecha_referencia=date(2026, 3, 1))
    assert estado == TERMINADO


# --- fecha_referencia por defecto ---


def test_fecha_referencia_por_defecto_usa_hoy():
    pagos = [_pago(CUOTA_1.id, Decimal("10000.00")), _pago(CUOTA_2.id, Decimal("10000.00"))]
    estado = calcular_estado_automatico([CUOTA_1, CUOTA_2], pagos, DIAS_GRACIA)
    assert estado == TERMINADO
