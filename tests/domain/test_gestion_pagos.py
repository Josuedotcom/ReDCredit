from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from redcredit.application.gestion_pagos import RegistrarPago
from redcredit.domain.entities.comprobante import Comprobante
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.exceptions import CreditoYaPagadoError, PagoExcedeSaldoTotalError

CREDITO = Credito(
    id=1,
    cliente_id=1,
    fecha_credito=date(2025, 12, 1),
    modalidad="Mensual",
    monto_prestado=Decimal("30000.00"),
    tasa_interes=Decimal("3"),
    tasa_cobros_admin=Decimal("2"),
    cuotas=3,
    valor_cuota=Decimal("10000.00"),
    pct_mora=Decimal("5"),  # 5% -- números redondos para que las cuentas sean verificables a mano
    dias_gracia=5,
    estado="ACTIVO",
    credito_anterior_id=None,
    pct_seguro_aplicado=Decimal("3"),
    pct_gestion_cupo_aplicado=Decimal("58"),
    pct_gestion_admin_aplicado=Decimal("39"),
    creado_por_usuario_id=7,
    creado_en=datetime.min,
)

USUARIO_ID = 7

# fecha_vencimiento de cada cuota, un mes aparte -- limite_gracia de la cuota 1
# (dias_gracia=5) es 2026-01-06.
CUOTA_1 = CuotaProgramada(id=101, credito_id=1, numero_cuota=1, fecha_vencimiento=date(2026, 1, 1), monto_esperado=Decimal("10000.00"))
CUOTA_2 = CuotaProgramada(id=102, credito_id=1, numero_cuota=2, fecha_vencimiento=date(2026, 2, 1), monto_esperado=Decimal("10000.00"))
CUOTA_3 = CuotaProgramada(id=103, credito_id=1, numero_cuota=3, fecha_vencimiento=date(2026, 3, 1), monto_esperado=Decimal("10000.00"))
CUOTA_4 = CuotaProgramada(id=104, credito_id=1, numero_cuota=4, fecha_vencimiento=date(2026, 4, 1), monto_esperado=Decimal("10000.00"))


class FakeCreditoRepository:
    """Fake en memoria: replica el contrato atómico de
    SqlAlchemyCreditoRepository.registrar_pago -- inserta Pagos + Comprobantes
    y elimina cuotas canceladas, todo junto (nunca a mitad)."""

    def __init__(self, credito: Credito | None, cronograma: list[CuotaProgramada]) -> None:
        self._credito = credito
        self._cronograma: dict[int, CuotaProgramada] = {c.id: c for c in cronograma}
        self._pagos: dict[int, Pago] = {}
        self._comprobantes: dict[int, Comprobante] = {}
        self._siguiente_pago_id = 1
        self._siguiente_comprobante_id = 1

    def get_by_id(self, credito_id: int) -> Credito | None:
        if self._credito is not None and credito_id == self._credito.id:
            return self._credito
        return None

    def get_cronograma(self, credito_id: int) -> list[CuotaProgramada]:
        if self._credito is None or credito_id != self._credito.id:
            return []
        return sorted(self._cronograma.values(), key=lambda c: c.numero_cuota)

    def get_pagos(self, credito_id: int) -> list[Pago]:
        return [p for p in self._pagos.values() if p.credito_id == credito_id]

    def registrar_pago(
        self,
        pagos_nuevos: list[Pago],
        comprobantes: list[Comprobante],
        cuotas_a_eliminar: list[int],
        nuevo_estado: str | None = None,
    ) -> list[Pago]:
        pagos_finales = []
        for pago in pagos_nuevos:
            pago_id = self._siguiente_pago_id
            self._siguiente_pago_id += 1
            pago_final = replace(pago, id=pago_id)
            self._pagos[pago_id] = pago_final
            pagos_finales.append(pago_final)

        if comprobantes and pagos_finales:
            primer_pago_id = pagos_finales[0].id
            for comprobante in comprobantes:
                comp_id = self._siguiente_comprobante_id
                self._siguiente_comprobante_id += 1
                self._comprobantes[comp_id] = replace(comprobante, id=comp_id, pago_id=primer_pago_id)

        for cuota_id in cuotas_a_eliminar:
            self._cronograma.pop(cuota_id, None)

        if nuevo_estado is not None and self._credito is not None:
            self._credito = replace(self._credito, estado=nuevo_estado)

        return pagos_finales


@pytest.fixture
def repo_tres_cuotas() -> FakeCreditoRepository:
    return FakeCreditoRepository(CREDITO, [CUOTA_1, CUOTA_2, CUOTA_3])


@pytest.fixture
def repo_cuatro_cuotas() -> FakeCreditoRepository:
    return FakeCreditoRepository(CREDITO, [CUOTA_1, CUOTA_2, CUOTA_3, CUOTA_4])


# --- Partial payment: mora paga primero, resto queda pendiente en la misma cuota ---


def test_pago_parcial_paga_mora_primero_y_deja_diferencia_pendiente_en_la_misma_cuota(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    # 10 dias de atraso sobre limite_gracia (2026-01-06): mora = 10000*0.05*10 = 5000.00
    fecha_abono = date(2026, 1, 16)

    pagos = caso_uso.ejecutar(
        credito_id=1,
        monto_total=Decimal("6000.00"),
        usuario_id=USUARIO_ID,
        fecha_abono=fecha_abono,
    )

    assert len(pagos) == 1
    pago = pagos[0]
    assert pago.cuota_programada_id == CUOTA_1.id
    # Mora (5000) se cubre completa antes de tocar el saldo de la cuota -- el
    # resto (1000) es lo unico que entra a monto_cuota_aplicado.
    assert pago.monto_mora_aplicado == Decimal("5000.00")
    assert pago.monto_cuota_aplicado == Decimal("1000.00")
    assert pago.monto_capital_aplicado == Decimal("0.00")
    assert pago.usuario_id == USUARIO_ID

    # Diferencia pendiente en la misma cuota: 10000 - 1000 = 9000
    cronograma = repo_tres_cuotas.get_cronograma(1)
    pagos_existentes = repo_tres_cuotas.get_pagos(1)
    aplicado = sum((p.monto_cuota_aplicado + p.monto_capital_aplicado for p in pagos_existentes), Decimal("0.00"))
    saldo_restante = CUOTA_1.monto_esperado - aplicado
    assert saldo_restante == Decimal("9000.00")


# --- Exact payment: cuota queda cubierta, sin cascada ---


def test_pago_exacto_cubre_mora_y_cuota_sin_generar_cascada(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    fecha_abono = date(2026, 1, 16)  # mora = 5000.00, lo_que_corresponde = 15000.00

    pagos = caso_uso.ejecutar(
        credito_id=1,
        monto_total=Decimal("15000.00"),
        usuario_id=USUARIO_ID,
        fecha_abono=fecha_abono,
    )

    assert len(pagos) == 1
    pago = pagos[0]
    assert pago.monto_mora_aplicado == Decimal("5000.00")
    assert pago.monto_cuota_aplicado == Decimal("10000.00")
    assert pago.monto_capital_aplicado == Decimal("0.00")


# --- Excess, cascades 2 cuotas ---


def test_excedente_cubre_cuota_actual_y_cascada_a_la_siguiente_completa(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    fecha_abono = date(2026, 1, 16)  # mora cuota 1 = 5000.00

    # 15000 (cuota1 completa: mora+saldo) + 10000 (cuota2 completa) = 25000
    pagos = caso_uso.ejecutar(
        credito_id=1,
        monto_total=Decimal("25000.00"),
        usuario_id=USUARIO_ID,
        fecha_abono=fecha_abono,
    )

    assert len(pagos) == 2
    assert pagos[0].cuota_programada_id == CUOTA_1.id
    assert pagos[0].monto_mora_aplicado == Decimal("5000.00")
    assert pagos[0].monto_cuota_aplicado == Decimal("10000.00")

    assert pagos[1].cuota_programada_id == CUOTA_2.id
    assert pagos[1].monto_mora_aplicado == Decimal("0.00")  # cuota futura, aun no vencida
    assert pagos[1].monto_cuota_aplicado == Decimal("10000.00")
    assert all(p.usuario_id == USUARIO_ID for p in pagos)


# --- Excess, cascades and runs out of cuotas ---


def test_excedente_que_supera_el_saldo_total_del_credito_lanza_error_sin_escribir_nada(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    fecha_abono = date(2026, 1, 16)  # mora cuota 1 = 5000.00

    # saldo total del credito = 15000 (cuota1+mora) + 10000 (cuota2) + 10000 (cuota3) = 35000
    with pytest.raises(PagoExcedeSaldoTotalError):
        caso_uso.ejecutar(
            credito_id=1,
            monto_total=Decimal("35001.00"),
            usuario_id=USUARIO_ID,
            fecha_abono=fecha_abono,
        )

    # Ni un Pago insertado, ni una CuotaProgramada eliminada.
    assert repo_tres_cuotas.get_pagos(1) == []
    assert len(repo_tres_cuotas.get_cronograma(1)) == 3


# --- Abono a capital, resto no exacto ---


def test_abono_a_capital_cancela_cuotas_finales_y_credita_resto_como_adelanto(repo_cuatro_cuotas):
    caso_uso = RegistrarPago(repo_cuatro_cuotas)
    # Sin atraso: fecha_abono justo en el limite de gracia -> mora = 0.00
    fecha_abono = date(2026, 1, 6)

    # 10000 (cuota1 completa, sin mora) + 24000 de excedente -> cancela 2
    # cuotas finales (20000) y deja un resto no exacto (4000) como adelanto.
    pagos = caso_uso.ejecutar(
        credito_id=1,
        monto_total=Decimal("34000.00"),
        usuario_id=USUARIO_ID,
        abono_a_capital=True,
        fecha_abono=fecha_abono,
    )

    assert len(pagos) == 2
    assert pagos[0].cuota_programada_id == CUOTA_1.id
    assert pagos[0].monto_mora_aplicado == Decimal("0.00")
    assert pagos[0].monto_cuota_aplicado == Decimal("10000.00")

    # El segundo Pago va atado a la nueva ultima cuota remanente (cuota 2,
    # porque las cuotas 3 y 4 -- las dos ultimas -- fueron canceladas).
    assert pagos[1].cuota_programada_id == CUOTA_2.id
    assert pagos[1].monto_capital_aplicado == Decimal("20000.00")
    assert pagos[1].monto_cuota_aplicado == Decimal("4000.00")
    assert pagos[1].monto_mora_aplicado == Decimal("0.00")

    cronograma_restante = repo_cuatro_cuotas.get_cronograma(1)
    assert {c.id for c in cronograma_restante} == {CUOTA_1.id, CUOTA_2.id}
    assert CUOTA_3.id not in {c.id for c in cronograma_restante}
    assert CUOTA_4.id not in {c.id for c in cronograma_restante}


def test_abono_a_capital_que_cancela_todas_las_posteriores_no_duplica_pago_en_cuota_actual(
    repo_tres_cuotas,
):
    # Hallazgo real de la revisión: cuando el excedente cancela TODAS las
    # cuotas posteriores (ninguna "nueva última cuota" queda), no debe crearse
    # un segundo Pago atado a cuota_actual -- ya tiene su propio Pago con el
    # saldo completo aplicado; un segundo Pago ahí duplicaría lo aplicado.
    caso_uso = RegistrarPago(repo_tres_cuotas)
    fecha_abono = date(2026, 1, 6)  # limite de gracia exacto -> mora = 0

    # 10000 (cuota1 completa) + 20000 excedente = cancela EXACTAMENTE las 2
    # cuotas posteriores (2 y 3) que quedan -- cuotas_restantes queda vacío.
    pagos = caso_uso.ejecutar(
        credito_id=1,
        monto_total=Decimal("30000.00"),
        usuario_id=USUARIO_ID,
        abono_a_capital=True,
        fecha_abono=fecha_abono,
    )

    # Un solo Pago -- el capital se fusiona en el primero, no un segundo atado
    # a la misma cuota_actual.
    assert len(pagos) == 1
    assert pagos[0].cuota_programada_id == CUOTA_1.id
    assert pagos[0].monto_cuota_aplicado == Decimal("10000.00")
    assert pagos[0].monto_capital_aplicado == Decimal("20000.00")
    assert pagos[0].monto_mora_aplicado == Decimal("0.00")

    cronograma_restante = repo_tres_cuotas.get_cronograma(1)
    assert {c.id for c in cronograma_restante} == {CUOTA_1.id}


def test_abono_a_capital_con_excedente_menor_a_una_cuota_acredita_a_la_proxima_no_a_la_ultima(
    repo_cuatro_cuotas,
):
    # Hallazgo real de la revisión: si el excedente no alcanza para cancelar
    # ninguna cuota completa, el resto debe acreditarse a la PRÓXIMA cuota
    # (misma orden FIFO que la cascada por defecto) -- nunca a la última del
    # cronograma.
    caso_uso = RegistrarPago(repo_cuatro_cuotas)
    fecha_abono = date(2026, 1, 6)

    # 10000 (cuota1 completa) + 5000 excedente -- no alcanza para cancelar
    # ninguna cuota (valor_cuota=10000), asi que cuotas_a_cancelar_count=0.
    pagos = caso_uso.ejecutar(
        credito_id=1,
        monto_total=Decimal("15000.00"),
        usuario_id=USUARIO_ID,
        abono_a_capital=True,
        fecha_abono=fecha_abono,
    )

    assert len(pagos) == 2
    assert pagos[1].cuota_programada_id == CUOTA_2.id  # la PRÓXIMA, no CUOTA_4
    assert pagos[1].monto_cuota_aplicado == Decimal("5000.00")
    assert pagos[1].monto_capital_aplicado == Decimal("0.00")

    # Ninguna cuota se cancela -- el cronograma completo sigue intacto.
    cronograma_restante = repo_cuatro_cuotas.get_cronograma(1)
    assert {c.id for c in cronograma_restante} == {CUOTA_1.id, CUOTA_2.id, CUOTA_3.id, CUOTA_4.id}


# --- Comprobante adjunto ---


def test_comprobantes_se_atan_al_primer_pago_generado(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    fecha_abono = date(2026, 1, 16)

    pagos = caso_uso.ejecutar(
        credito_id=1,
        monto_total=Decimal("15000.00"),
        usuario_id=USUARIO_ID,
        fecha_abono=fecha_abono,
        rutas_comprobante=["comprobantes/2026/foto1.jpg", "comprobantes/2026/foto2.jpg"],
    )

    primer_pago_id = pagos[0].id
    comprobantes = list(repo_tres_cuotas._comprobantes.values())
    assert len(comprobantes) == 2
    assert all(c.pago_id == primer_pago_id for c in comprobantes)


# --- Crédito ya totalmente pagado ---


def test_credito_ya_totalmente_pagado_lanza_error(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)

    # Cubre las 3 cuotas completas de una sola vez (sin mora, a tiempo).
    caso_uso.ejecutar(credito_id=1, monto_total=Decimal("30000.00"), usuario_id=USUARIO_ID, fecha_abono=date(2025, 12, 20))

    with pytest.raises(CreditoYaPagadoError):
        caso_uso.ejecutar(credito_id=1, monto_total=Decimal("100.00"), usuario_id=USUARIO_ID, fecha_abono=date(2026, 5, 1))


def test_credito_inexistente_lanza_el_mismo_error_que_credito_ya_pagado():
    # Cronograma vacio para un credito_id inexistente produce el mismo efecto
    # que "todas las cuotas cubiertas" -- decision documentada en
    # CreditoYaPagadoError (domain/exceptions.py).
    repo = FakeCreditoRepository(None, [])
    caso_uso = RegistrarPago(repo)

    with pytest.raises(CreditoYaPagadoError):
        caso_uso.ejecutar(credito_id=999, monto_total=Decimal("100.00"), usuario_id=USUARIO_ID)


# --- Validaciones defensivas ---


def test_monto_total_cero_o_negativo_lanza_value_error(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)

    with pytest.raises(ValueError):
        caso_uso.ejecutar(credito_id=1, monto_total=Decimal("0"), usuario_id=USUARIO_ID)
    with pytest.raises(ValueError):
        caso_uso.ejecutar(credito_id=1, monto_total=Decimal("-100"), usuario_id=USUARIO_ID)


def test_fecha_abono_futura_lanza_value_error(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    manana = date.today() + timedelta(days=1)

    with pytest.raises(ValueError):
        caso_uso.ejecutar(
            credito_id=1, monto_total=Decimal("100.00"), usuario_id=USUARIO_ID, fecha_abono=manana
        )


def test_fecha_abono_anterior_a_fecha_credito_lanza_value_error(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    antes_del_credito = CREDITO.fecha_credito - timedelta(days=1)

    with pytest.raises(ValueError):
        caso_uso.ejecutar(
            credito_id=1,
            monto_total=Decimal("100.00"),
            usuario_id=USUARIO_ID,
            fecha_abono=antes_del_credito,
        )


# --- Estado automático (Historia 7) ---


def test_pago_que_deja_el_saldo_total_en_cero_transiciona_el_credito_a_terminado(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)

    # Cubre las 3 cuotas completas de una sola vez (sin mora, a tiempo).
    caso_uso.ejecutar(
        credito_id=1, monto_total=Decimal("30000.00"), usuario_id=USUARIO_ID, fecha_abono=date(2025, 12, 20)
    )

    assert repo_tres_cuotas.get_by_id(1).estado == "TERMINADO"


def test_pago_parcial_que_deja_una_cuota_atrasada_transiciona_el_credito_a_atrasado(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    # 10 dias de atraso sobre limite_gracia (2026-01-06): tras pagar la mora,
    # queda un saldo pendiente en CUOTA_1 que sigue atrasada.
    fecha_abono = date(2026, 1, 16)

    caso_uso.ejecutar(credito_id=1, monto_total=Decimal("6000.00"), usuario_id=USUARIO_ID, fecha_abono=fecha_abono)

    assert repo_tres_cuotas.get_by_id(1).estado == "ATRASADO"


def test_pago_que_no_deja_cuotas_atrasadas_ni_saldo_en_cero_mantiene_activo(repo_tres_cuotas):
    caso_uso = RegistrarPago(repo_tres_cuotas)
    # A tiempo, sin cubrir el credito completo -- sigue ACTIVO.
    fecha_abono = date(2025, 12, 20)

    caso_uso.ejecutar(credito_id=1, monto_total=Decimal("5000.00"), usuario_id=USUARIO_ID, fecha_abono=fecha_abono)

    assert repo_tres_cuotas.get_by_id(1).estado == "ACTIVO"


def test_pago_sobre_credito_refinanciado_no_altera_su_estado():
    # FR-16: el motor automático (RegistrarPago) debe ignorar por completo un
    # Credito ya en REFINANCIADO/INACTIVO, incluso si una cuota vence sin pagar.
    credito_refinanciado = replace(CREDITO, estado="REFINANCIADO")
    repo = FakeCreditoRepository(credito_refinanciado, [CUOTA_1, CUOTA_2, CUOTA_3])
    caso_uso = RegistrarPago(repo)
    fecha_abono = date(2026, 1, 16)  # atrasado -- igual no debe cambiar el estado

    caso_uso.ejecutar(credito_id=1, monto_total=Decimal("6000.00"), usuario_id=USUARIO_ID, fecha_abono=fecha_abono)

    assert repo.get_by_id(1).estado == "REFINANCIADO"


def test_pago_sobre_credito_inactivo_no_altera_su_estado():
    credito_inactivo = replace(CREDITO, estado="INACTIVO")
    repo = FakeCreditoRepository(credito_inactivo, [CUOTA_1, CUOTA_2, CUOTA_3])
    caso_uso = RegistrarPago(repo)

    caso_uso.ejecutar(
        credito_id=1, monto_total=Decimal("30000.00"), usuario_id=USUARIO_ID, fecha_abono=date(2025, 12, 20)
    )

    assert repo.get_by_id(1).estado == "INACTIVO"
