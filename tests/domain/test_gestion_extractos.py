from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from redcredit.application.gestion_extractos import GenerarExtracto, ListarHistorialExtractos
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.extracto_generado import ExtractoGenerado
from redcredit.domain.entities.pago import Pago
from redcredit.domain.exceptions import CreditoNoEncontradoError, FormatoExtractoInvalidoError
from redcredit.domain.services.mora import calcular_mora_acumulada

CLIENTE = Cliente(
    id=1,
    codigo="CLI-00001",
    nombre_apellidos="Ana Pérez",
    cedula="001-1111111-1",
    direccion="Calle 1",
    telefono="809-555-0001",
)

CREDITO = Credito(
    id=1,
    cliente_id=1,
    fecha_credito=date(2025, 12, 1),
    modalidad="Mensual",
    monto_prestado=Decimal("50000.00"),
    tasa_interes=Decimal("3"),
    tasa_cobros_admin=Decimal("2"),
    cuotas=5,
    valor_cuota=Decimal("10000.00"),
    pct_mora=Decimal("5"),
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

# fecha_vencimiento muy en el pasado a propósito -- garantiza mora > 0 sobre
# la cuota_actual sin importar en qué fecha real corra el test (nunca en el
# futuro respecto a "hoy").
CUOTA_1 = CuotaProgramada(id=101, credito_id=1, numero_cuota=1, fecha_vencimiento=date(2020, 1, 1), monto_esperado=Decimal("10000.00"))
CUOTA_2 = CuotaProgramada(id=102, credito_id=1, numero_cuota=2, fecha_vencimiento=date(2020, 2, 1), monto_esperado=Decimal("10000.00"))
CUOTA_3 = CuotaProgramada(id=103, credito_id=1, numero_cuota=3, fecha_vencimiento=date(2020, 3, 1), monto_esperado=Decimal("10000.00"))
CUOTA_4 = CuotaProgramada(id=104, credito_id=1, numero_cuota=4, fecha_vencimiento=date(2020, 4, 1), monto_esperado=Decimal("10000.00"))
CUOTA_5 = CuotaProgramada(id=105, credito_id=1, numero_cuota=5, fecha_vencimiento=date(2020, 5, 1), monto_esperado=Decimal("10000.00"))
CRONOGRAMA_COMPLETO = [CUOTA_1, CUOTA_2, CUOTA_3, CUOTA_4, CUOTA_5]


def _pago_completo(cuota: CuotaProgramada) -> Pago:
    return Pago(
        id=0,
        credito_id=1,
        cuota_programada_id=cuota.id,
        fecha_abono=date(2020, 1, 15),
        monto_total=cuota.monto_esperado,
        monto_mora_aplicado=Decimal("0.00"),
        monto_cuota_aplicado=cuota.monto_esperado,
        monto_capital_aplicado=Decimal("0.00"),
        usuario_id=USUARIO_ID,
    )


class FakeCreditoRepository:
    """Fake mínimo: solo lo que GenerarExtracto/ListarHistorialExtractos
    necesitan de CreditoRepository."""

    def __init__(self, credito: Credito | None, cronograma: list[CuotaProgramada], pagos: list[Pago]) -> None:
        self._credito = credito
        self._cronograma = cronograma
        self._pagos = pagos

    def get_by_id(self, credito_id: int) -> Credito | None:
        if self._credito is not None and credito_id == self._credito.id:
            return self._credito
        return None

    def get_cronograma(self, credito_id: int) -> list[CuotaProgramada]:
        return self._cronograma

    def get_pagos(self, credito_id: int) -> list[Pago]:
        return self._pagos


class FakeClienteRepository:
    def __init__(self, cliente: Cliente | None) -> None:
        self._cliente = cliente

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        if self._cliente is not None and cliente_id == self._cliente.id:
            return self._cliente
        return None

    def get_by_cedula(self, cedula: str) -> Cliente | None:
        raise NotImplementedError

    def search(self, query: str) -> list[Cliente]:
        raise NotImplementedError

    def create(self, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente:
        raise NotImplementedError

    def update(self, cliente_id: int, nombre_apellidos: str, cedula: str, direccion: str, telefono: str):
        raise NotImplementedError


class FakeExtractoRepository:
    """Fake en memoria: `create` congela lo que recibe (mismo contrato que
    SqlAlchemyExtractoRepository -- solo asigna id/fecha_generacion reales,
    nunca toca los snapshot_*)."""

    def __init__(self) -> None:
        self._extractos: list[ExtractoGenerado] = []
        self._siguiente_id = 1

    def create(self, extracto: ExtractoGenerado) -> ExtractoGenerado:
        nuevo = replace(extracto, id=self._siguiente_id, fecha_generacion=datetime(2026, 1, 1))
        self._siguiente_id += 1
        self._extractos.append(nuevo)
        return nuevo

    def list_by_credito(self, credito_id: int) -> list[ExtractoGenerado]:
        return [e for e in self._extractos if e.credito_id == credito_id]


class FakeExportadorExtracto:
    """Registra cada llamada para poder verificar que GenerarExtracto le pasó
    exactamente los datos y el formato esperados -- nunca genera bytes reales."""

    def __init__(self) -> None:
        self.llamadas: list[tuple] = []

    def generar(self, datos, formato: str) -> bytes:
        self.llamadas.append((datos, formato))
        return f"FAKE-{formato}".encode()


@pytest.fixture
def cliente_repo() -> FakeClienteRepository:
    return FakeClienteRepository(CLIENTE)


@pytest.fixture
def extracto_repo() -> FakeExtractoRepository:
    return FakeExtractoRepository()


@pytest.fixture
def exportador() -> FakeExportadorExtracto:
    return FakeExportadorExtracto()


# --- 2 de 5 cuotas pagadas, cuota actual (3) sin vencer aún relativo a "hoy" ---


def test_generar_extracto_2_de_5_cuotas_pagadas(cliente_repo, extracto_repo, exportador):
    pagos = [_pago_completo(CUOTA_1), _pago_completo(CUOTA_2)]
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, pagos)
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    archivo, extracto = caso_uso.ejecutar(credito_id=1, formato="pdf")

    assert extracto.snapshot_cuotas_pagadas == 2
    assert extracto.snapshot_cuotas_pendientes == 3
    assert extracto.snapshot_proximo_vencimiento == CUOTA_3.fecha_vencimiento
    assert archivo == b"FAKE-pdf"


def test_generar_extracto_persiste_el_extracto_generado(cliente_repo, extracto_repo, exportador):
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, [])
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    _, extracto = caso_uso.ejecutar(credito_id=1, formato="excel")

    assert extracto.id != 0
    assert extracto_repo.list_by_credito(1) == [extracto]


def test_generar_extracto_pasa_los_datos_del_cliente_al_exportador(cliente_repo, extracto_repo, exportador):
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, [])
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    caso_uso.ejecutar(credito_id=1, formato="captura")

    datos, formato = exportador.llamadas[0]
    assert formato == "captura"
    assert datos.cliente_nombre == CLIENTE.nombre_apellidos
    assert datos.cliente_cedula == CLIENTE.cedula


# --- Cuota actual atrasada: el saldo incluye la mora acumulada ---


def test_generar_extracto_incluye_mora_de_la_cuota_actual_en_el_saldo(cliente_repo, extracto_repo, exportador):
    # Ninguna cuota pagada -- cuota_actual es CUOTA_1, vencida desde 2020 (mora > 0
    # sin importar la fecha real de hoy).
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, [])
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    _, extracto = caso_uso.ejecutar(credito_id=1, formato="pdf")

    mora_esperada = calcular_mora_acumulada(
        Decimal("10000.00"), CREDITO.pct_mora, CUOTA_1.fecha_vencimiento, CREDITO.dias_gracia, date.today()
    )
    saldo_esperado = Decimal("50000.00") + mora_esperada  # 5 cuotas x 10000 sin pagar + mora
    assert mora_esperada > 0
    assert extracto.snapshot_saldo == saldo_esperado


# --- Credito TERMINADO (todas las cuotas cubiertas) ---


def test_generar_extracto_de_credito_terminado(cliente_repo, extracto_repo, exportador):
    pagos = [_pago_completo(c) for c in CRONOGRAMA_COMPLETO]
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, pagos)
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    _, extracto = caso_uso.ejecutar(credito_id=1, formato="pdf")

    assert extracto.snapshot_saldo == Decimal("0.00")
    assert extracto.snapshot_cuotas_pendientes == 0
    assert extracto.snapshot_cuotas_pagadas == 5
    assert extracto.snapshot_proximo_vencimiento is None


# --- Formato inválido (I/O Matrix): rechazado antes de cualquier trabajo ---


def test_generar_extracto_con_formato_invalido_lanza_formato_invalido(cliente_repo, extracto_repo, exportador):
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, [])
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    with pytest.raises(FormatoExtractoInvalidoError):
        caso_uso.ejecutar(credito_id=1, formato="algo_raro")

    assert extracto_repo.list_by_credito(1) == []
    assert exportador.llamadas == []


def test_formato_invalido_se_valida_antes_que_credito_inexistente(cliente_repo, extracto_repo, exportador):
    credito_repo = FakeCreditoRepository(None, [], [])
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    with pytest.raises(FormatoExtractoInvalidoError):
        caso_uso.ejecutar(credito_id=999, formato="algo_raro")


# --- Credito inexistente (I/O Matrix) ---


def test_generar_extracto_de_credito_inexistente_lanza_credito_no_encontrado(cliente_repo, extracto_repo, exportador):
    credito_repo = FakeCreditoRepository(None, [], [])
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)

    with pytest.raises(CreditoNoEncontradoError):
        caso_uso.ejecutar(credito_id=999, formato="pdf")

    assert extracto_repo.list_by_credito(999) == []
    assert exportador.llamadas == []


# --- ListarHistorialExtractos ---


def test_listar_historial_devuelve_vacio_cuando_no_hay_extractos(cliente_repo, extracto_repo):
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, [])
    caso_uso = ListarHistorialExtractos(credito_repo, extracto_repo)

    assert caso_uso.ejecutar(credito_id=1) == []


def test_listar_historial_de_credito_inexistente_lanza_credito_no_encontrado(extracto_repo):
    credito_repo = FakeCreditoRepository(None, [], [])
    caso_uso = ListarHistorialExtractos(credito_repo, extracto_repo)

    with pytest.raises(CreditoNoEncontradoError):
        caso_uso.ejecutar(credito_id=999)


def test_historial_devuelve_valores_congelados_sin_recalcular_tras_nuevos_pagos(
    cliente_repo, extracto_repo, exportador
):
    # Genera el Extracto con 0 cuotas pagadas -- luego "registra" un pago nuevo
    # directamente en el FakeCreditoRepository (fuera de GenerarExtracto) y
    # confirma que el Historial sigue devolviendo el snapshot original (AD-4:
    # nunca se re-deriva en la lectura).
    credito_repo = FakeCreditoRepository(CREDITO, CRONOGRAMA_COMPLETO, [])
    generar = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)
    _, extracto_original = generar.ejecutar(credito_id=1, formato="pdf")
    assert extracto_original.snapshot_cuotas_pagadas == 0

    credito_repo._pagos.append(_pago_completo(CUOTA_1))

    historial = ListarHistorialExtractos(credito_repo, extracto_repo)
    resultado = historial.ejecutar(credito_id=1)

    assert len(resultado) == 1
    assert resultado[0].snapshot_cuotas_pagadas == 0
