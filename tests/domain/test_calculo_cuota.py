from decimal import Decimal

import pytest

from redcredit.domain.services.calculo_cuota import calcular_cuota


def test_calcular_cuota_caso_estandar_coincide_con_referencia_calculada_a_mano():
    # monto=10000, tasa_acumulada=5%, cuotas=12 -- PMT = monto * r / (1 - (1+r)^-12)
    # con r=0.05: 10000 * 0.05 / (1 - 1.05**-12) = 1128.2541... -> 1128.25
    # (referencia calculada independientemente, verificable a mano contra una
    # tabla de amortización francesa estándar).
    cuota = calcular_cuota(Decimal("10000"), Decimal("5"), 12)

    assert cuota == Decimal("1128.25")


def test_calcular_cuota_con_tasa_acumulada_cero_es_division_simple():
    # Sin este corto-circuito, la fórmula PMT estándar divide entre
    # (1 - (1+0)**-n) == 0 -- ZeroDivisionError.
    cuota = calcular_cuota(Decimal("10000"), Decimal("0"), 4)

    assert cuota == Decimal("2500.00")


def test_calcular_cuota_con_tasa_acumulada_cero_no_divide_exacto_redondea_half_up():
    cuota = calcular_cuota(Decimal("10000"), Decimal("0"), 3)

    # 10000 / 3 = 3333.3333... -> ROUND_HALF_UP a 2 decimales
    assert cuota == Decimal("3333.33")


def test_calcular_cuota_redondea_con_round_half_up_no_half_even():
    # 100.01 / 2 = 50.005 exacto -- el punto medio distingue ROUND_HALF_UP (50.01,
    # lo que exige el spec) de ROUND_HALF_EVEN (50.00, el default de Decimal.quantize).
    cuota = calcular_cuota(Decimal("100.01"), Decimal("0"), 2)

    assert cuota == Decimal("50.01")


def test_calcular_cuota_con_cuotas_cero_lanza_value_error():
    # Sin este guard, cuotas=0 llega a la division simple (rama tasa=0) y
    # produce un ZeroDivisionError crudo en vez de un error de dominio claro.
    with pytest.raises(ValueError):
        calcular_cuota(Decimal("10000"), Decimal("5"), 0)


def test_calcular_cuota_con_monto_cero_lanza_value_error():
    with pytest.raises(ValueError):
        calcular_cuota(Decimal("0"), Decimal("5"), 12)


def test_calcular_cuota_con_tasa_negativa_lanza_value_error():
    with pytest.raises(ValueError):
        calcular_cuota(Decimal("10000"), Decimal("-1"), 12)
