from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from redcredit.application.gestion_creditos import CrearCredito
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.entities.configuracion_comision import ConfiguracionComision
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.exceptions import (
    ClienteNoEncontradoError,
    ConfiguracionComisionNoEncontradaError,
    CreditoNoEncontradoError,
)

CLIENTE = Cliente(
    id=1,
    codigo="CLI-00001",
    nombre_apellidos="Ana Pérez",
    cedula="001-1111111-1",
    direccion="Calle 1",
    telefono="809-555-0001",
)

OTRO_CLIENTE = Cliente(
    id=2,
    codigo="CLI-00002",
    nombre_apellidos="Beto Gómez",
    cedula="001-2222222-2",
    direccion="Calle 2",
    telefono="809-555-0002",
)


class FakeClienteRepository:
    def __init__(self, clientes: list[Cliente]) -> None:
        self._por_id = {c.id: c for c in clientes}

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        return self._por_id.get(cliente_id)


class FakeConfiguracionComisionRepository:
    def __init__(self) -> None:
        self._versiones: list[ConfiguracionComision] = []
        self._siguiente_id = 1

    def get_vigente(self) -> ConfiguracionComision | None:
        return self._versiones[-1] if self._versiones else None

    def agregar_version(
        self, pct_seguro: Decimal, pct_gestion_cupo: Decimal, pct_gestion_admin: Decimal
    ) -> ConfiguracionComision:
        from datetime import datetime, timezone

        configuracion = ConfiguracionComision(
            id=self._siguiente_id,
            pct_seguro=pct_seguro,
            pct_gestion_cupo=pct_gestion_cupo,
            pct_gestion_admin=pct_gestion_admin,
            vigente_desde=datetime.now(timezone.utc),
            activo=True,
            creado_por_usuario_id=1,
        )
        self._siguiente_id += 1
        self._versiones.append(configuracion)
        return configuracion


class FakeCreditoRepository:
    """Fake en memoria: replica el contrato de SqlAlchemyCreditoRepository --
    inserta Credito + Cronograma "atómicamente" (todo o nada, sin excepción a mitad)."""

    def __init__(self) -> None:
        self._creditos: dict[int, Credito] = {}
        self._cuotas_por_credito: dict[int, list[CuotaProgramada]] = {}
        self._siguiente_id = 1
        self._siguiente_cuota_id = 1

    def get_by_id(self, credito_id: int) -> Credito | None:
        return self._creditos.get(credito_id)

    def create(self, credito: Credito, cuotas_programadas: list[CuotaProgramada]) -> Credito:
        credito_id = self._siguiente_id
        self._siguiente_id += 1
        credito_final = replace(credito, id=credito_id)

        cuotas_finales = []
        for cuota in cuotas_programadas:
            cuota_final = replace(cuota, id=self._siguiente_cuota_id, credito_id=credito_id)
            self._siguiente_cuota_id += 1
            cuotas_finales.append(cuota_final)

        self._creditos[credito_id] = credito_final
        self._cuotas_por_credito[credito_id] = cuotas_finales
        return credito_final


@pytest.fixture
def cliente_repo() -> FakeClienteRepository:
    return FakeClienteRepository([CLIENTE, OTRO_CLIENTE])


@pytest.fixture
def comision_repo() -> FakeConfiguracionComisionRepository:
    return FakeConfiguracionComisionRepository()


@pytest.fixture
def credito_repo() -> FakeCreditoRepository:
    return FakeCreditoRepository()


@pytest.fixture
def caso_uso(credito_repo, cliente_repo, comision_repo) -> CrearCredito:
    return CrearCredito(credito_repo, cliente_repo, comision_repo)


# --- Create, valid ---


def test_crear_credito_valido_calcula_cuota_via_pmt_sobre_tasa_acumulada(
    caso_uso, credito_repo, comision_repo
):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    credito = caso_uso.ejecutar(
        cliente_id=CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("3"),
        tasa_cobros_admin=Decimal("2"),
        cuotas=12,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
    )

    # PMT sobre 5% combinado (3 + 2), no 3% solo -- ver test_calculo_cuota.py
    # para la referencia calculada a mano.
    assert credito.valor_cuota == Decimal("1128.25")
    assert credito.tasa_interes == Decimal("3")
    assert credito.tasa_cobros_admin == Decimal("2")
    assert credito.estado == "ACTIVO"
    assert credito.modalidad == "Mensual"
    assert credito.credito_anterior_id is None
    assert credito.creado_por_usuario_id == 7

    cuotas = credito_repo._cuotas_por_credito[credito.id]
    assert len(cuotas) == 12
    assert all(c.monto_esperado == Decimal("1128.25") for c in cuotas)


def test_crear_credito_genera_cronograma_con_vencimientos_mensuales_desde_fecha_credito(
    caso_uso, credito_repo, comision_repo
):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    credito = caso_uso.ejecutar(
        cliente_id=CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("3"),
        tasa_cobros_admin=Decimal("2"),
        cuotas=3,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
    )

    cuotas = sorted(credito_repo._cuotas_por_credito[credito.id], key=lambda c: c.numero_cuota)
    assert [c.numero_cuota for c in cuotas] == [1, 2, 3]
    assert all(c.credito_id == credito.id for c in cuotas)

    # Cada vencimiento un mes más separado, empezando un mes después de fecha_credito.
    for indice, cuota in enumerate(cuotas, start=1):
        meses_extra = indice
        mes_esperado = (credito.fecha_credito.month - 1 + meses_extra) % 12 + 1
        assert cuota.fecha_vencimiento.month == mes_esperado
    # Estrictamente creciente.
    assert [c.fecha_vencimiento for c in cuotas] == sorted(c.fecha_vencimiento for c in cuotas)


def test_cronograma_recorta_dia_31_a_fin_de_mes_en_meses_mas_cortos(
    caso_uso, credito_repo, comision_repo
):
    # fecha_credito 31-ene-2026: la cuota 1 (28-feb, 2026 no es bisiesto) y la
    # cuota 3 (30-abr, abril tiene 30 dias) deben recortar el dia, nunca
    # "desbordar" a marzo/mayo. La cuota 4 (31-may) vuelve a caer justo en 31
    # porque mayo si tiene 31 dias -- confirma que el recorte no arrastra el
    # dia reducido a los meses siguientes (cada cuota se calcula desde la
    # fecha_credito original, no de forma acumulativa).
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    credito = caso_uso.ejecutar(
        cliente_id=CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("3"),
        tasa_cobros_admin=Decimal("2"),
        cuotas=4,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
        fecha_credito=date(2026, 1, 31),
    )

    cuotas = sorted(credito_repo._cuotas_por_credito[credito.id], key=lambda c: c.numero_cuota)
    vencimientos = [c.fecha_vencimiento for c in cuotas]
    assert vencimientos == [
        date(2026, 2, 28),  # recortado: febrero 2026 no es bisiesto
        date(2026, 3, 31),  # marzo si tiene 31
        date(2026, 4, 30),  # recortado: abril tiene 30
        date(2026, 5, 31),  # vuelve a 31, no arrastra el recorte de abril
    ]


def test_cronograma_respeta_29_febrero_en_anio_bisiesto(caso_uso, credito_repo, comision_repo):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    credito = caso_uso.ejecutar(
        cliente_id=CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("3"),
        tasa_cobros_admin=Decimal("2"),
        cuotas=1,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
        fecha_credito=date(2028, 1, 31),  # 2028 es bisiesto
    )

    cuota = credito_repo._cuotas_por_credito[credito.id][0]
    assert cuota.fecha_vencimiento == date(2028, 2, 29)


# --- Create, tasa_acumulada = 0 ---


def test_crear_credito_con_tasa_acumulada_cero_divide_monto_entre_cuotas(
    caso_uso, credito_repo, comision_repo
):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    credito = caso_uso.ejecutar(
        cliente_id=CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("0"),
        tasa_cobros_admin=Decimal("0"),
        cuotas=10,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
    )

    assert credito.valor_cuota == Decimal("1000.00")


# --- Create, unknown cliente_id ---


def test_crear_credito_con_cliente_inexistente_lanza_error_y_no_persiste_nada(
    caso_uso, credito_repo, comision_repo
):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    with pytest.raises(ClienteNoEncontradoError):
        caso_uso.ejecutar(
            cliente_id=9999,
            monto_prestado=Decimal("10000"),
            tasa_interes=Decimal("3"),
            tasa_cobros_admin=Decimal("2"),
            cuotas=12,
            pct_mora=Decimal("1"),
            dias_gracia=5,
            creado_por_usuario_id=7,
        )

    assert credito_repo._creditos == {}


# --- Create, no active comisión config ---


def test_crear_credito_sin_comision_vigente_lanza_error_y_no_persiste_nada(caso_uso, credito_repo):
    with pytest.raises(ConfiguracionComisionNoEncontradaError):
        caso_uso.ejecutar(
            cliente_id=CLIENTE.id,
            monto_prestado=Decimal("10000"),
            tasa_interes=Decimal("3"),
            tasa_cobros_admin=Decimal("2"),
            cuotas=12,
            pct_mora=Decimal("1"),
            dias_gracia=5,
            creado_por_usuario_id=7,
        )

    assert credito_repo._creditos == {}


# --- Snapshot de comisión ---


def test_snapshot_de_comision_no_cambia_si_la_configuracion_cambia_despues(
    caso_uso, credito_repo, comision_repo
):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    credito = caso_uso.ejecutar(
        cliente_id=CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("3"),
        tasa_cobros_admin=Decimal("2"),
        cuotas=12,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
    )

    assert credito.pct_seguro_aplicado == Decimal("3")
    assert credito.pct_gestion_cupo_aplicado == Decimal("58")
    assert credito.pct_gestion_admin_aplicado == Decimal("39")

    # La config cambia después de crear el Credito -- el snapshot ya guardado no se altera.
    comision_repo.agregar_version(Decimal("5"), Decimal("55"), Decimal("40"))

    assert credito.pct_seguro_aplicado == Decimal("3")
    assert credito.pct_gestion_cupo_aplicado == Decimal("58")
    assert credito.pct_gestion_admin_aplicado == Decimal("39")


# --- Refinanciación: credito_anterior_id (Historia 7, FR-17) ---


def test_crear_credito_con_credito_anterior_valido_lo_enlaza(caso_uso, credito_repo, comision_repo):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))
    kwargs = dict(
        cliente_id=CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("3"),
        tasa_cobros_admin=Decimal("2"),
        cuotas=12,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
    )
    credito_anterior = caso_uso.ejecutar(**kwargs)

    nuevo_credito = caso_uso.ejecutar(**kwargs, credito_anterior_id=credito_anterior.id)

    assert nuevo_credito.credito_anterior_id == credito_anterior.id
    # Sin efecto cascada: el Credito anterior no se toca (Boundaries & Constraints).
    assert credito_repo.get_by_id(credito_anterior.id).estado == "ACTIVO"


def test_crear_credito_con_credito_anterior_inexistente_lanza_error_y_no_persiste_nada(
    caso_uso, credito_repo, comision_repo
):
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))

    with pytest.raises(CreditoNoEncontradoError):
        caso_uso.ejecutar(
            cliente_id=CLIENTE.id,
            monto_prestado=Decimal("10000"),
            tasa_interes=Decimal("3"),
            tasa_cobros_admin=Decimal("2"),
            cuotas=12,
            pct_mora=Decimal("1"),
            dias_gracia=5,
            creado_por_usuario_id=7,
            credito_anterior_id=9999,
        )

    assert credito_repo._creditos == {}


def test_crear_credito_con_credito_anterior_de_otro_cliente_lanza_error_y_no_persiste_nada(
    caso_uso, credito_repo, comision_repo
):
    # FR-17 preserva "la cadena completa de refinanciaciones" de UN cliente --
    # un credito_anterior_id que pertenece a otro cliente rompería esa cadena,
    # así que debe tratarse igual que un id inexistente.
    comision_repo.agregar_version(Decimal("3"), Decimal("58"), Decimal("39"))
    credito_de_otro_cliente = caso_uso.ejecutar(
        cliente_id=OTRO_CLIENTE.id,
        monto_prestado=Decimal("10000"),
        tasa_interes=Decimal("3"),
        tasa_cobros_admin=Decimal("2"),
        cuotas=12,
        pct_mora=Decimal("1"),
        dias_gracia=5,
        creado_por_usuario_id=7,
    )

    with pytest.raises(CreditoNoEncontradoError):
        caso_uso.ejecutar(
            cliente_id=CLIENTE.id,
            monto_prestado=Decimal("10000"),
            tasa_interes=Decimal("3"),
            tasa_cobros_admin=Decimal("2"),
            cuotas=12,
            pct_mora=Decimal("1"),
            dias_gracia=5,
            creado_por_usuario_id=7,
            credito_anterior_id=credito_de_otro_cliente.id,
        )
