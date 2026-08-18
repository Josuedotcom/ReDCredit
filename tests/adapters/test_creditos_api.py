from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from redcredit.adapters.api.auth import get_usuario_repository
from redcredit.adapters.api.clientes import get_cliente_repository
from redcredit.adapters.api.configuracion_comision import get_configuracion_comision_repository
from redcredit.adapters.api.creditos import get_credito_repository
from redcredit.adapters.api.main import app
from redcredit.adapters.auth.jwt import crear_token
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.entities.configuracion_comision import ConfiguracionComision
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.entities.usuario import Usuario

USUARIO = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")

CLIENTE = Cliente(
    id=1,
    codigo="CLI-00001",
    nombre_apellidos="Ana Pérez",
    cedula="001-1111111-1",
    direccion="Calle 1",
    telefono="809-555-0001",
)


class FakeUsuarioRepository:
    """Solo lo necesario para que get_current_usuario resuelva el token (AD-6)."""

    def __init__(self, usuarios: list[Usuario]) -> None:
        self._por_id = {u.id: u for u in usuarios}

    def get_by_login(self, login: str) -> Usuario | None:
        return next((u for u in self._por_id.values() if u.login == login), None)

    def get_by_id(self, usuario_id: int) -> Usuario | None:
        return self._por_id.get(usuario_id)

    def create(self, nombre: str, login: str, password_hash: str) -> Usuario:
        raise NotImplementedError


class FakeClienteRepository:
    def __init__(self, clientes: list[Cliente]) -> None:
        self._por_id = {c.id: c for c in clientes}

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        return self._por_id.get(cliente_id)

    def get_by_cedula(self, cedula: str) -> Cliente | None:
        return next((c for c in self._por_id.values() if c.cedula == cedula), None)

    def search(self, query: str) -> list[Cliente]:
        raise NotImplementedError

    def create(self, nombre_apellidos, cedula, direccion, telefono) -> Cliente:
        raise NotImplementedError

    def update(self, cliente_id, nombre_apellidos, cedula, direccion, telefono):
        raise NotImplementedError


class FakeConfiguracionComisionRepository:
    def __init__(self, version: ConfiguracionComision | None = None) -> None:
        self._version = version

    def get_vigente(self) -> ConfiguracionComision | None:
        return self._version

    def create(self, pct_seguro, pct_gestion_cupo, pct_gestion_admin, creado_por_usuario_id):
        raise NotImplementedError


class FakeCreditoRepository:
    def __init__(self) -> None:
        self._creditos: dict[int, Credito] = {}
        self._cuotas_por_credito: dict[int, list[CuotaProgramada]] = {}
        self._pagos_por_credito: dict[int, list[Pago]] = {}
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
        self._pagos_por_credito[credito_id] = []
        return credito_final

    def list_by_cliente(self, cliente_id: int) -> list[Credito]:
        return [c for c in self._creditos.values() if c.cliente_id == cliente_id]

    def get_cronograma(self, credito_id: int) -> list[CuotaProgramada]:
        return list(self._cuotas_por_credito.get(credito_id, []))

    def get_pagos(self, credito_id: int) -> list[Pago]:
        return list(self._pagos_por_credito.get(credito_id, []))

    def actualizar_estado_automatico(self, credito_id: int, nuevo_estado: str) -> Credito:
        credito_final = replace(self._creditos[credito_id], estado=nuevo_estado)
        self._creditos[credito_id] = credito_final
        return credito_final

    def cambiar_estado_manual(self, credito_id: int, nuevo_estado: str, usuario_id: int) -> Credito:
        credito_final = replace(
            self._creditos[credito_id],
            estado=nuevo_estado,
            estado_modificado_por_usuario_id=usuario_id,
            estado_modificado_en=datetime.now(timezone.utc),
        )
        self._creditos[credito_id] = credito_final
        return credito_final


COMISION_VIGENTE = ConfiguracionComision(
    id=1,
    pct_seguro=Decimal("3"),
    pct_gestion_cupo=Decimal("58"),
    pct_gestion_admin=Decimal("39"),
    vigente_desde=datetime.now(timezone.utc),
    activo=True,
    creado_por_usuario_id=1,
)


@pytest.fixture
def credito_repo() -> FakeCreditoRepository:
    return FakeCreditoRepository()


@pytest.fixture
def cliente_repo() -> FakeClienteRepository:
    return FakeClienteRepository([CLIENTE])


@pytest.fixture
def comision_repo() -> FakeConfiguracionComisionRepository:
    return FakeConfiguracionComisionRepository(COMISION_VIGENTE)


@pytest.fixture
def client(credito_repo, cliente_repo, comision_repo) -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_credito_repository] = lambda: credito_repo
    app.dependency_overrides[get_cliente_repository] = lambda: cliente_repo
    app.dependency_overrides[get_configuracion_comision_repository] = lambda: comision_repo
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def token() -> str:
    return crear_token(USUARIO.id)


@pytest.fixture
def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


PAYLOAD_VALIDO = {
    "cliente_id": CLIENTE.id,
    "monto_prestado": 10000,
    "tasa_interes": 3,
    "tasa_cobros_admin": 2,
    "cuotas": 12,
    "pct_mora": 1,
    "dias_gracia": 5,
}


# --- Create, valid ---


def test_crear_credito_valido_devuelve_201_con_cuota_via_pmt(client, auth_headers, credito_repo):
    respuesta = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers)

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["valor_cuota"] == "1128.25"
    assert cuerpo["estado"] == "ACTIVO"
    assert cuerpo["modalidad"] == "Mensual"
    assert cuerpo["cliente_id"] == CLIENTE.id
    assert cuerpo["creado_por_usuario_id"] == USUARIO.id
    assert cuerpo["pct_seguro_aplicado"] == "3"
    assert cuerpo["pct_gestion_cupo_aplicado"] == "58"
    assert cuerpo["pct_gestion_admin_aplicado"] == "39"

    cuotas = credito_repo._cuotas_por_credito[cuerpo["id"]]
    assert len(cuotas) == 12


# --- Create, tasa_acumulada = 0 ---


def test_crear_credito_con_tasa_acumulada_cero_devuelve_201_con_division_exacta(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "tasa_interes": 0, "tasa_cobros_admin": 0, "cuotas": 10}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 201
    assert respuesta.json()["valor_cuota"] == "1000.00"


# --- Create, unknown cliente_id ---


def test_crear_credito_con_cliente_inexistente_devuelve_404(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "cliente_id": 9999}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 404
    assert respuesta.json() == {
        "error": {"code": "cliente_no_encontrado", "message": "Cliente no encontrado"}
    }


# --- Create, no active comisión config ---


def test_crear_credito_sin_comision_vigente_devuelve_404(client, auth_headers):
    app.dependency_overrides[get_configuracion_comision_repository] = lambda: FakeConfiguracionComisionRepository(
        None
    )

    respuesta = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers)

    assert respuesta.status_code == 404
    assert respuesta.json() == {
        "error": {
            "code": "configuracion_no_encontrada",
            "message": "Todavía no hay una configuración de comisión",
        }
    }


# --- Create, invalid amounts ---


def test_crear_credito_con_monto_prestado_cero_devuelve_422(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "monto_prestado": 0}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "validacion_invalida", "message": "Datos de entrada inválidos"}
    }


def test_crear_credito_con_monto_prestado_negativo_devuelve_422(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "monto_prestado": -100}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "validacion_invalida", "message": "Datos de entrada inválidos"}
    }


def test_crear_credito_con_cuotas_menor_a_uno_devuelve_422(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "cuotas": 0}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "validacion_invalida", "message": "Datos de entrada inválidos"}
    }


def test_crear_credito_con_cuotas_mayor_a_360_devuelve_422(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "cuotas": 361}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 422


def test_crear_credito_con_dias_gracia_mayor_a_90_devuelve_422(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "dias_gracia": 91}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 422


# --- Any route, no token ---


def test_crear_credito_sin_token_devuelve_401(client):
    respuesta = client.post("/creditos/", json=PAYLOAD_VALIDO)

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


# --- Historial de creditos de un cliente (FR-4) ---


def test_listar_creditos_de_cliente_devuelve_solo_los_de_ese_cliente(client, auth_headers):
    client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers)
    client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers)

    respuesta = client.get(f"/creditos/?cliente_id={CLIENTE.id}", headers=auth_headers)

    assert respuesta.status_code == 200
    assert len(respuesta.json()) == 2


def test_listar_creditos_de_cliente_inexistente_devuelve_404(client, auth_headers):
    respuesta = client.get("/creditos/?cliente_id=9999", headers=auth_headers)

    assert respuesta.status_code == 404
    assert respuesta.json() == {
        "error": {"code": "cliente_no_encontrado", "message": "Cliente no encontrado"}
    }


def test_listar_creditos_de_cliente_sin_token_devuelve_401(client):
    respuesta = client.get(f"/creditos/?cliente_id={CLIENTE.id}")

    assert respuesta.status_code == 401


# --- Refinanciación: credito_anterior_id (Historia 7, FR-17) ---


def test_crear_credito_con_credito_anterior_valido_enlaza_el_id(client, auth_headers):
    primero = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers).json()

    payload = {**PAYLOAD_VALIDO, "credito_anterior_id": primero["id"]}
    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 201
    assert respuesta.json()["credito_anterior_id"] == primero["id"]


def test_crear_credito_sin_credito_anterior_lo_deja_en_none(client, auth_headers):
    respuesta = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers)

    assert respuesta.json()["credito_anterior_id"] is None


def test_crear_credito_con_credito_anterior_inexistente_devuelve_422(client, auth_headers):
    payload = {**PAYLOAD_VALIDO, "credito_anterior_id": 9999}

    respuesta = client.post("/creditos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "credito_no_encontrado", "message": "Crédito no encontrado"}
    }


# --- Cambio manual de estado: PATCH /creditos/{id}/estado (Historia 7, FR-16) ---


def test_patch_estado_a_refinanciado_devuelve_200_con_estado_y_auditoria(client, auth_headers):
    creado = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers).json()

    respuesta = client.patch(
        f"/creditos/{creado['id']}/estado", json={"nuevo_estado": "REFINANCIADO"}, headers=auth_headers
    )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "REFINANCIADO"
    assert cuerpo["estado_modificado_por_usuario_id"] == USUARIO.id
    assert cuerpo["estado_modificado_en"] is not None


def test_patch_estado_a_inactivo_devuelve_200(client, auth_headers):
    creado = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers).json()

    respuesta = client.patch(
        f"/creditos/{creado['id']}/estado", json={"nuevo_estado": "INACTIVO"}, headers=auth_headers
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "INACTIVO"


def test_patch_estado_con_valor_no_permitido_devuelve_422(client, auth_headers):
    creado = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers).json()

    respuesta = client.patch(
        f"/creditos/{creado['id']}/estado", json={"nuevo_estado": "ACTIVO"}, headers=auth_headers
    )

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {
            "code": "estado_invalido",
            "message": "El nuevo estado debe ser REFINANCIADO o INACTIVO",
        }
    }


def test_patch_estado_de_credito_inexistente_devuelve_422(client, auth_headers):
    respuesta = client.patch("/creditos/9999/estado", json={"nuevo_estado": "INACTIVO"}, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "credito_no_encontrado", "message": "Crédito no encontrado"}
    }


def test_patch_estado_sin_token_devuelve_401(client):
    respuesta = client.patch("/creditos/1/estado", json={"nuevo_estado": "INACTIVO"})

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


# --- Self-heal del estado automático al listar (Historia 7, Design Notes) ---


def test_listar_creditos_recalcula_a_atrasado_cuando_hay_una_cuota_vencida_sin_cubrir(
    client, auth_headers, credito_repo
):
    creado = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers).json()
    cuotas = credito_repo._cuotas_por_credito[creado["id"]]
    credito_repo._cuotas_por_credito[creado["id"]] = [replace(cuotas[0], fecha_vencimiento=date(2020, 1, 1))] + cuotas[1:]

    respuesta = client.get(f"/creditos/?cliente_id={CLIENTE.id}", headers=auth_headers)

    assert respuesta.status_code == 200
    credito_actualizado = next(c for c in respuesta.json() if c["id"] == creado["id"])
    assert credito_actualizado["estado"] == "ATRASADO"
    # El self-heal también debe persistir vía actualizar_estado_automatico.
    assert credito_repo.get_by_id(creado["id"]).estado == "ATRASADO"


def test_listar_creditos_no_toca_el_estado_de_un_credito_ya_refinanciado(client, auth_headers, credito_repo):
    creado = client.post("/creditos/", json=PAYLOAD_VALIDO, headers=auth_headers).json()
    client.patch(f"/creditos/{creado['id']}/estado", json={"nuevo_estado": "REFINANCIADO"}, headers=auth_headers)
    cuotas = credito_repo._cuotas_por_credito[creado["id"]]
    credito_repo._cuotas_por_credito[creado["id"]] = [replace(cuotas[0], fecha_vencimiento=date(2020, 1, 1))] + cuotas[1:]

    respuesta = client.get(f"/creditos/?cliente_id={CLIENTE.id}", headers=auth_headers)

    credito_actualizado = next(c for c in respuesta.json() if c["id"] == creado["id"])
    assert credito_actualizado["estado"] == "REFINANCIADO"
