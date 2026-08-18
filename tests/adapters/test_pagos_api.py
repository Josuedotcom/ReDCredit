from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from redcredit.adapters.api.auth import get_usuario_repository
from redcredit.adapters.api.creditos import get_credito_repository
from redcredit.adapters.api.main import app
from redcredit.adapters.auth.jwt import crear_token
from redcredit.domain.entities.comprobante import Comprobante
from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada
from redcredit.domain.entities.pago import Pago
from redcredit.domain.entities.usuario import Usuario

USUARIO = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")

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

CUOTA_1 = CuotaProgramada(id=101, credito_id=1, numero_cuota=1, fecha_vencimiento=date(2026, 1, 1), monto_esperado=Decimal("10000.00"))
CUOTA_2 = CuotaProgramada(id=102, credito_id=1, numero_cuota=2, fecha_vencimiento=date(2026, 2, 1), monto_esperado=Decimal("10000.00"))
CUOTA_3 = CuotaProgramada(id=103, credito_id=1, numero_cuota=3, fecha_vencimiento=date(2026, 3, 1), monto_esperado=Decimal("10000.00"))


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


class FakeCreditoRepository:
    """Implementa el contrato completo de CreditoRepository -- las rutas de
    /creditos y /creditos/{id}/pagos comparten la misma dependencia
    (get_credito_repository)."""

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

    def create(self, credito: Credito, cuotas_programadas: list[CuotaProgramada]) -> Credito:
        raise NotImplementedError

    def list_by_cliente(self, cliente_id: int) -> list[Credito]:
        raise NotImplementedError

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
def credito_repo() -> FakeCreditoRepository:
    return FakeCreditoRepository(CREDITO, [CUOTA_1, CUOTA_2, CUOTA_3])


@pytest.fixture
def client(credito_repo) -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_credito_repository] = lambda: credito_repo
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def token() -> str:
    return crear_token(USUARIO.id)


@pytest.fixture
def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# --- Partial payment ---


def test_registrar_pago_parcial_devuelve_201_con_un_solo_pago(client, auth_headers):
    payload = {"monto_total": 6000, "fecha_abono": "2026-01-16"}

    respuesta = client.post("/creditos/1/pagos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert len(cuerpo) == 1
    assert cuerpo[0]["monto_mora_aplicado"] == "5000.00"
    assert cuerpo[0]["monto_cuota_aplicado"] == "1000.00"
    assert cuerpo[0]["usuario_id"] == USUARIO.id


# --- Excess, cascades 2 cuotas ---


def test_registrar_pago_con_excedente_devuelve_201_con_dos_pagos(client, auth_headers):
    payload = {"monto_total": 25000, "fecha_abono": "2026-01-16"}

    respuesta = client.post("/creditos/1/pagos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert len(cuerpo) == 2
    assert cuerpo[0]["cuota_programada_id"] == CUOTA_1.id
    assert cuerpo[1]["cuota_programada_id"] == CUOTA_2.id


# --- Abono a capital ---


def test_registrar_pago_con_abono_a_capital_cancela_la_cuota_final(client, auth_headers, credito_repo):
    payload = {
        "monto_total": 24000,
        "fecha_abono": "2026-01-06",
        "abono_a_capital": True,
    }

    respuesta = client.post("/creditos/1/pagos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert len(cuerpo) == 2
    assert cuerpo[1]["monto_capital_aplicado"] == "10000.00"
    assert cuerpo[1]["monto_cuota_aplicado"] == "4000.00"

    cronograma_restante = credito_repo.get_cronograma(1)
    assert {c.id for c in cronograma_restante} == {CUOTA_1.id, CUOTA_2.id}


# --- Comprobante adjunto ---


def test_registrar_pago_con_comprobantes_los_ata_al_primer_pago(client, auth_headers, credito_repo):
    payload = {
        "monto_total": 15000,
        "fecha_abono": "2026-01-16",
        "rutas_comprobante": ["comprobantes/2026/foto1.jpg", "comprobantes/2026/foto2.jpg"],
    }

    respuesta = client.post("/creditos/1/pagos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 201
    primer_pago_id = respuesta.json()[0]["id"]
    comprobantes = list(credito_repo._comprobantes.values())
    assert len(comprobantes) == 2
    assert all(c.pago_id == primer_pago_id for c in comprobantes)


# --- Excess exceeds total saldo ---


def test_registrar_pago_que_excede_el_saldo_total_devuelve_422(client, auth_headers):
    payload = {"monto_total": 35001, "fecha_abono": "2026-01-16"}

    respuesta = client.post("/creditos/1/pagos/", json=payload, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {
            "code": "pago_excede_saldo_total",
            "message": "El monto del pago excede el saldo total pendiente del crédito",
        }
    }


# --- Crédito ya totalmente pagado ---


def test_registrar_pago_sobre_credito_ya_pagado_devuelve_422(client, auth_headers):
    client.post("/creditos/1/pagos/", json={"monto_total": 30000, "fecha_abono": "2025-12-20"}, headers=auth_headers)

    respuesta = client.post("/creditos/1/pagos/", json={"monto_total": 100, "fecha_abono": "2026-05-01"}, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "credito_ya_pagado", "message": "El crédito ya está completamente pagado"}
    }


# --- Invalid amounts ---


def test_registrar_pago_con_monto_cero_devuelve_422(client, auth_headers):
    respuesta = client.post("/creditos/1/pagos/", json={"monto_total": 0}, headers=auth_headers)

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "validacion_invalida", "message": "Datos de entrada inválidos"}
    }


# --- No token ---


def test_registrar_pago_sin_token_devuelve_401(client):
    respuesta = client.post("/creditos/1/pagos/", json={"monto_total": 6000})

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}
