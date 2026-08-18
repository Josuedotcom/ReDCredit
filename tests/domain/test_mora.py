from datetime import date, timedelta
from decimal import Decimal

import pytest

from redcredit.domain.services.mora import calcular_mora_acumulada, esta_atrasada

FECHA_VENCIMIENTO = date(2026, 1, 1)
DIAS_GRACIA = 5
LIMITE_GRACIA = FECHA_VENCIMIENTO + timedelta(days=DIAS_GRACIA)  # 2026-01-06


def test_esta_atrasada_antes_del_limite_de_gracia_es_falso():
    fecha_actual = LIMITE_GRACIA - timedelta(days=1)

    assert esta_atrasada(FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual) is False


def test_esta_atrasada_exactamente_en_el_limite_de_gracia_es_falso():
    # El boundary es inclusivo del período de gracia -- FR-13 exige que
    # fecha_actual EXCEDA estrictamente el límite, no que lo alcance.
    assert esta_atrasada(FECHA_VENCIMIENTO, DIAS_GRACIA, LIMITE_GRACIA) is False


def test_esta_atrasada_un_dia_despues_del_limite_es_verdadero():
    fecha_actual = LIMITE_GRACIA + timedelta(days=1)

    assert esta_atrasada(FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual) is True


def test_esta_atrasada_n_dias_despues_del_limite_es_verdadero():
    fecha_actual = LIMITE_GRACIA + timedelta(days=10)

    assert esta_atrasada(FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual) is True


def test_calcular_mora_no_atrasada_es_cero():
    fecha_actual = LIMITE_GRACIA - timedelta(days=1)

    mora = calcular_mora_acumulada(
        Decimal("1000"), Decimal("5"), FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual
    )

    assert mora == Decimal("0.00")


def test_calcular_mora_exactamente_en_el_limite_de_gracia_es_cero():
    mora = calcular_mora_acumulada(
        Decimal("1000"), Decimal("5"), FECHA_VENCIMIENTO, DIAS_GRACIA, LIMITE_GRACIA
    )

    assert mora == Decimal("0.00")


def test_calcular_mora_un_dia_pasado_el_limite():
    fecha_actual = LIMITE_GRACIA + timedelta(days=1)

    # 1000 * (5/100) * 1 = 50.00
    mora = calcular_mora_acumulada(
        Decimal("1000"), Decimal("5"), FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual
    )

    assert mora == Decimal("50.00")


def test_calcular_mora_diez_dias_es_exactamente_diez_veces_el_caso_de_un_dia():
    # Lineal, no compuesto -- el resultado a N días debe ser exactamente N
    # veces el resultado a 1 día con el mismo monto_pendiente/pct_mora.
    un_dia = calcular_mora_acumulada(
        Decimal("1000"),
        Decimal("5"),
        FECHA_VENCIMIENTO,
        DIAS_GRACIA,
        LIMITE_GRACIA + timedelta(days=1),
    )
    diez_dias = calcular_mora_acumulada(
        Decimal("1000"),
        Decimal("5"),
        FECHA_VENCIMIENTO,
        DIAS_GRACIA,
        LIMITE_GRACIA + timedelta(days=10),
    )

    assert diez_dias == un_dia * 10


def test_calcular_mora_con_monto_pendiente_cero_es_cero_sin_importar_dias_atraso():
    fecha_actual = LIMITE_GRACIA + timedelta(days=30)

    mora = calcular_mora_acumulada(
        Decimal("0"), Decimal("5"), FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual
    )

    assert mora == Decimal("0.00")


def test_calcular_mora_con_pct_mora_cero_es_cero_sin_importar_dias_atraso():
    fecha_actual = LIMITE_GRACIA + timedelta(days=30)

    mora = calcular_mora_acumulada(
        Decimal("1000"), Decimal("0"), FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual
    )

    assert mora == Decimal("0.00")


def test_calcular_mora_redondea_con_round_half_up_no_half_even():
    # 1000.55 * (7/100) * 1 = 70.0385 -- el tercer decimal (5, exacto en el
    # punto medio del redondeo a centavos) distingue ROUND_HALF_UP (70.04,
    # lo que exige el spec) de ROUND_HALF_EVEN (70.04 igual en este caso
    # particular por casualidad -- se usa 70.035 puro como el verdadero punto
    # medio para que la distincion sea real).
    fecha_actual = LIMITE_GRACIA + timedelta(days=1)

    mora = calcular_mora_acumulada(
        Decimal("1000.50"), Decimal("7"), FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual
    )

    # 1000.50 * 0.07 * 1 = 70.035 -- ROUND_HALF_UP redondea a 70.04;
    # ROUND_HALF_EVEN (el default de Decimal.quantize) redondearia a 70.04
    # tambien aca por ser par -- se verifica con un segundo caso donde el
    # digito anterior es impar para que ambos modos realmente diverjan.
    assert mora == Decimal("70.04")

    # Caso donde HALF_UP y HALF_EVEN divergen de verdad: digito anterior impar.
    fecha_actual_2 = LIMITE_GRACIA + timedelta(days=1)
    mora_2 = calcular_mora_acumulada(
        Decimal("1000.10"), Decimal("5"), FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual_2
    )
    # 1000.10 * 0.05 * 1 = 50.005 -- HALF_UP -> 50.01; HALF_EVEN -> 50.00
    # (0 es par). Si alguien cambia el modo de redondeo, este assert falla.
    assert mora_2 == Decimal("50.01")


def test_calcular_mora_coincide_con_referencia_calculada_a_mano():
    # monto=5000, pct=3%, 4 dias de atraso: 5000 * 0.03 * 4 = 600.00
    # (referencia independiente, no solo consistencia interna con el caso de 1 dia).
    fecha_actual = LIMITE_GRACIA + timedelta(days=4)

    mora = calcular_mora_acumulada(
        Decimal("5000"), Decimal("3"), FECHA_VENCIMIENTO, DIAS_GRACIA, fecha_actual
    )

    assert mora == Decimal("600.00")


def test_calcular_mora_con_monto_pendiente_negativo_lanza_value_error():
    with pytest.raises(ValueError):
        calcular_mora_acumulada(
            Decimal("-1"), Decimal("5"), FECHA_VENCIMIENTO, DIAS_GRACIA, LIMITE_GRACIA + timedelta(days=1)
        )


def test_calcular_mora_con_pct_mora_negativo_lanza_value_error():
    with pytest.raises(ValueError):
        calcular_mora_acumulada(
            Decimal("1000"), Decimal("-1"), FECHA_VENCIMIENTO, DIAS_GRACIA, LIMITE_GRACIA + timedelta(days=1)
        )


def test_calcular_mora_con_dias_gracia_negativo_lanza_value_error():
    with pytest.raises(ValueError):
        calcular_mora_acumulada(
            Decimal("1000"), Decimal("5"), FECHA_VENCIMIENTO, -1, LIMITE_GRACIA + timedelta(days=1)
        )


def test_esta_atrasada_con_dias_gracia_negativo_lanza_value_error():
    with pytest.raises(ValueError):
        esta_atrasada(FECHA_VENCIMIENTO, -1, LIMITE_GRACIA)
