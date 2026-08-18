import io
from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image

from redcredit.adapters.api.clientes import get_cliente_repository
from redcredit.adapters.api.creditos import get_credito_repository
from redcredit.adapters.api.extractos import get_extracto_repository
from redcredit.adapters.api.auth import get_usuario_repository
from redcredit.adapters.api.main import app
from redcredit.adapters.auth.jwt import crear_token
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.extracto_generado import ExtractoGenerado
from redcredit.domain.entities.pago import Pago
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.services.mora import calcular_mora_acumulada

USUARIO = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")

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
    monto_prestado=Decimal("30000.00"),
    tasa_interes=Decimal("3"),
    tasa_cobros_admin=Decimal("2"),
    cuotas=3,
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

CUOTA_1 = CuotaProgramada(id=101, credito_id=1, numero_cuota=1, fecha_vencimiento=date(2020, 1, 1), monto_esperado=Decimal("10000.00"))
CUOTA_2 = CuotaProgramada(id=102, credito_id=1, numero_cuota=2, fecha_vencimiento=date(2020, 2, 1), monto_esperado=Decimal("10000.00"))
CUOTA_3 = CuotaProgramada(id=103, credito_id=1, numero_cuota=3, fecha_vencimiento=date(2020, 3, 1), monto_esperado=Decimal("10000.00"))


class FakeUsuarioRepository:
    def __init__(self, usuarios: list[Usuario]) -> None:
        self._por_id = {u.id: u for u in usuarios}

    def get_by_login(self, login: str) -> Usuario | None:
        return next((u for u in self._por_id.values() if u.login == login), None)

    def get_by_id(self, usuario_id: int) -> Usuario | None:
        return self._por_id.get(usuario_id)

    def create(self, nombre: str, login: str, password_hash: str) -> Usuario:
        raise NotImplementedError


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


class FakeCreditoRepository:
    """Solo lo que GenerarExtracto/ListarHistorialExtractos necesitan de
    CreditoRepository."""

    def __init__(self, credito: Credito | None, cronograma: list[CuotaProgramada]) -> None:
        self._credito = credito
        self._cronograma = cronograma
        self._pagos: list[Pago] = []

    def get_by_id(self, credito_id: int) -> Credito | None:
        if self._credito is not None and credito_id == self._credito.id:
            return self._credito
        return None

    def get_cronograma(self, credito_id: int) -> list[CuotaProgramada]:
        if self._credito is None or credito_id != self._credito.id:
            return []
        return self._cronograma

    def get_pagos(self, credito_id: int) -> list[Pago]:
        return self._pagos


class FakeExtractoRepository:
    def __init__(self) -> None:
        self._extractos: list[ExtractoGenerado] = []
        self._siguiente_id = 1

    def create(self, extracto: ExtractoGenerado) -> ExtractoGenerado:
        from dataclasses import replace

        nuevo = replace(extracto, id=self._siguiente_id, fecha_generacion=datetime(2026, 1, 1))
        self._siguiente_id += 1
        self._extractos.append(nuevo)
        return nuevo

    def list_by_credito(self, credito_id: int) -> list[ExtractoGenerado]:
        return [e for e in self._extractos if e.credito_id == credito_id]


@pytest.fixture
def credito_repo() -> FakeCreditoRepository:
    return FakeCreditoRepository(CREDITO, [CUOTA_1, CUOTA_2, CUOTA_3])


@pytest.fixture
def extracto_repo() -> FakeExtractoRepository:
    return FakeExtractoRepository()


@pytest.fixture
def client(credito_repo, extracto_repo) -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_credito_repository] = lambda: credito_repo
    app.dependency_overrides[get_cliente_repository] = lambda: FakeClienteRepository(CLIENTE)
    app.dependency_overrides[get_extracto_repository] = lambda: extracto_repo
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def token() -> str:
    return crear_token(USUARIO.id)


@pytest.fixture
def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# --- Generar Extracto: cada formato ---


def test_generar_extracto_pdf_devuelve_200_con_bytes_pdf(client, auth_headers, extracto_repo):
    respuesta = client.post("/creditos/1/extractos/?formato=pdf", headers=auth_headers)

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == "application/pdf"
    assert respuesta.content.startswith(b"%PDF")
    assert 'filename="extracto_credito_1.pdf"' in respuesta.headers["content-disposition"]
    assert len(extracto_repo.list_by_credito(1)) == 1


def test_generar_extracto_excel_devuelve_200_con_workbook_cargable(client, auth_headers, extracto_repo):
    respuesta = client.post("/creditos/1/extractos/?formato=excel", headers=auth_headers)

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(io.BytesIO(respuesta.content))
    assert workbook.active.cell(row=1, column=1).value == "Extracto de Crédito"
    assert len(extracto_repo.list_by_credito(1)) == 1


def test_generar_extracto_captura_devuelve_200_con_png_cargable(client, auth_headers, extracto_repo):
    respuesta = client.post("/creditos/1/extractos/?formato=captura", headers=auth_headers)

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == "image/png"
    imagen = Image.open(io.BytesIO(respuesta.content))
    assert imagen.format == "PNG"
    assert len(extracto_repo.list_by_credito(1)) == 1


# --- Formato inválido (I/O Matrix) ---


def test_generar_extracto_con_formato_invalido_devuelve_422(client, auth_headers, extracto_repo):
    respuesta = client.post("/creditos/1/extractos/?formato=algo_raro", headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {
            "code": "formato_extracto_invalido",
            "message": "El formato debe ser pdf, excel o captura",
        }
    }
    assert extracto_repo.list_by_credito(1) == []


# --- Credito inexistente (I/O Matrix) ---


def test_generar_extracto_de_credito_inexistente_devuelve_422(auth_headers):
    credito_repo = FakeCreditoRepository(None, [])
    extracto_repo = FakeExtractoRepository()
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_credito_repository] = lambda: credito_repo
    app.dependency_overrides[get_cliente_repository] = lambda: FakeClienteRepository(CLIENTE)
    app.dependency_overrides[get_extracto_repository] = lambda: extracto_repo
    with TestClient(app) as test_client:
        respuesta = test_client.post("/creditos/999/extractos/?formato=pdf", headers=auth_headers)
    app.dependency_overrides.clear()

    assert respuesta.status_code == 422
    assert respuesta.json() == {"error": {"code": "credito_no_encontrado", "message": "Crédito no encontrado"}}


# --- Historial ---


def test_listar_historial_vacio_cuando_no_hay_extractos(client, auth_headers):
    respuesta = client.get("/creditos/1/extractos/", headers=auth_headers)

    assert respuesta.status_code == 200
    assert respuesta.json() == []


def test_listar_historial_devuelve_extractos_generados_previamente(client, auth_headers):
    client.post("/creditos/1/extractos/?formato=pdf", headers=auth_headers)
    client.post("/creditos/1/extractos/?formato=excel", headers=auth_headers)

    respuesta = client.get("/creditos/1/extractos/", headers=auth_headers)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert len(cuerpo) == 2
    assert [e["formato"] for e in cuerpo] == ["pdf", "excel"]
    # Cada campo del snapshot, no solo `formato` -- una fila con
    # snapshot_cuotas_pagadas/pendientes invertidos, o credito_id mal armado,
    # seguiría pasando las aserciones de arriba sin este chequeo.
    mora_esperada = calcular_mora_acumulada(
        Decimal("10000.00"), CREDITO.pct_mora, CUOTA_1.fecha_vencimiento, CREDITO.dias_gracia, date.today()
    )
    saldo_esperado = Decimal("30000.00") + mora_esperada  # 3 cuotas x 10000 sin pagar + mora de CUOTA_1
    primero = cuerpo[0]
    assert primero["credito_id"] == 1
    assert Decimal(primero["snapshot_saldo"]) == saldo_esperado
    assert primero["snapshot_cuotas_pagadas"] == 0
    assert primero["snapshot_cuotas_pendientes"] == 3
    assert primero["snapshot_proximo_vencimiento"] == CUOTA_1.fecha_vencimiento.isoformat()


def test_listar_historial_de_credito_inexistente_devuelve_422(auth_headers):
    credito_repo = FakeCreditoRepository(None, [])
    extracto_repo = FakeExtractoRepository()
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_credito_repository] = lambda: credito_repo
    app.dependency_overrides[get_cliente_repository] = lambda: FakeClienteRepository(CLIENTE)
    app.dependency_overrides[get_extracto_repository] = lambda: extracto_repo
    with TestClient(app) as test_client:
        respuesta = test_client.get("/creditos/999/extractos/", headers=auth_headers)
    app.dependency_overrides.clear()

    assert respuesta.status_code == 422
    assert respuesta.json() == {"error": {"code": "credito_no_encontrado", "message": "Crédito no encontrado"}}


# --- Sin token ---


def test_generar_extracto_sin_token_devuelve_401(client):
    respuesta = client.post("/creditos/1/extractos/?formato=pdf")

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


def test_listar_historial_sin_token_devuelve_401(client):
    respuesta = client.get("/creditos/1/extractos/")

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}
