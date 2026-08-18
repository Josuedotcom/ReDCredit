from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from redcredit.adapters.api.auth import get_usuario_repository
from redcredit.adapters.api.configuracion_comision import get_configuracion_comision_repository
from redcredit.adapters.api.main import app
from redcredit.adapters.auth.jwt import crear_token
from redcredit.domain.entities.configuracion_comision import ConfiguracionComision
from redcredit.domain.entities.usuario import Usuario

USUARIO = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")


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


class FakeConfiguracionComisionRepository:
    """Fake en memoria: replica el contrato de SqlAlchemyConfiguracionComisionRepository."""

    def __init__(self) -> None:
        self._versiones: list[ConfiguracionComision] = []
        self._siguiente_id = 1

    def get_vigente(self) -> ConfiguracionComision | None:
        return self._versiones[-1] if self._versiones else None

    def create(
        self,
        pct_seguro: Decimal,
        pct_gestion_cupo: Decimal,
        pct_gestion_admin: Decimal,
        creado_por_usuario_id: int,
    ) -> ConfiguracionComision:
        configuracion = ConfiguracionComision(
            id=self._siguiente_id,
            pct_seguro=pct_seguro,
            pct_gestion_cupo=pct_gestion_cupo,
            pct_gestion_admin=pct_gestion_admin,
            vigente_desde=datetime.now(timezone.utc),
            activo=True,
            creado_por_usuario_id=creado_por_usuario_id,
        )
        self._siguiente_id += 1
        self._versiones.append(configuracion)
        return configuracion


@pytest.fixture
def configuracion_repo() -> FakeConfiguracionComisionRepository:
    return FakeConfiguracionComisionRepository()


@pytest.fixture
def client(configuracion_repo: FakeConfiguracionComisionRepository) -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_configuracion_comision_repository] = lambda: configuracion_repo
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def token() -> str:
    return crear_token(USUARIO.id)


@pytest.fixture
def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# --- Create ---


def test_crear_configuracion_valida_devuelve_201_con_atribucion(client, auth_headers):
    respuesta = client.post(
        "/configuracion-comision/",
        json={"pct_seguro": 3, "pct_gestion_cupo": 58, "pct_gestion_admin": 39},
        headers=auth_headers,
    )

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["pct_seguro"] == "3"
    assert cuerpo["pct_gestion_cupo"] == "58"
    assert cuerpo["pct_gestion_admin"] == "39"
    assert cuerpo["creado_por_usuario_id"] == USUARIO.id


def test_crear_configuracion_con_suma_distinta_de_100_devuelve_422(client, auth_headers):
    respuesta = client.post(
        "/configuracion-comision/",
        json={"pct_seguro": 3, "pct_gestion_cupo": 58, "pct_gestion_admin": 39 - 1},
        headers=auth_headers,
    )

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {
            "code": "comision_invalida",
            "message": "Los porcentajes de comisión deben sumar exactamente 100",
        }
    }


def test_crear_configuracion_con_porcentaje_fuera_de_rango_devuelve_422(client, auth_headers):
    respuesta = client.post(
        "/configuracion-comision/",
        json={"pct_seguro": -1, "pct_gestion_cupo": 58, "pct_gestion_admin": 43},
        headers=auth_headers,
    )

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "validacion_invalida", "message": "Datos de entrada inválidos"}
    }


def test_crear_configuracion_con_porcentaje_mayor_a_100_devuelve_422(client, auth_headers):
    respuesta = client.post(
        "/configuracion-comision/",
        json={"pct_seguro": 120, "pct_gestion_cupo": 0, "pct_gestion_admin": 0},
        headers=auth_headers,
    )

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "validacion_invalida", "message": "Datos de entrada inválidos"}
    }


def test_crear_configuracion_con_mas_de_dos_decimales_devuelve_422(client, auth_headers):
    """33.334 + 33.333 + 33.333 == 100 exacto en Decimal, pero la columna es
    Numeric(5, 2) -- sin este rechazo, cada valor se truncaría a 33.33 al
    persistir y la fila guardada sumaría 99.99, rompiendo la invariante que
    CrearConfiguracionComision cree estar garantizando."""
    respuesta = client.post(
        "/configuracion-comision/",
        json={"pct_seguro": 33.334, "pct_gestion_cupo": 33.333, "pct_gestion_admin": 33.333},
        headers=auth_headers,
    )

    assert respuesta.status_code == 422
    assert respuesta.json() == {
        "error": {"code": "validacion_invalida", "message": "Datos de entrada inválidos"}
    }


def test_crear_configuracion_sin_token_devuelve_401(client):
    respuesta = client.post(
        "/configuracion-comision/",
        json={"pct_seguro": 3, "pct_gestion_cupo": 58, "pct_gestion_admin": 39},
    )

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


# --- Get ---


def test_obtener_configuracion_sin_versiones_devuelve_404(client, auth_headers):
    respuesta = client.get("/configuracion-comision/", headers=auth_headers)

    assert respuesta.status_code == 404
    assert respuesta.json() == {
        "error": {
            "code": "configuracion_no_encontrada",
            "message": "Todavía no hay una configuración de comisión",
        }
    }


def test_obtener_configuracion_con_versiones_devuelve_la_mas_reciente(client, auth_headers):
    client.post(
        "/configuracion-comision/",
        json={"pct_seguro": 3, "pct_gestion_cupo": 58, "pct_gestion_admin": 39},
        headers=auth_headers,
    )
    client.post(
        "/configuracion-comision/",
        json={"pct_seguro": 5, "pct_gestion_cupo": 55, "pct_gestion_admin": 40},
        headers=auth_headers,
    )

    respuesta = client.get("/configuracion-comision/", headers=auth_headers)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["pct_seguro"] == "5"
    assert cuerpo["pct_gestion_cupo"] == "55"
    assert cuerpo["pct_gestion_admin"] == "40"


def test_obtener_configuracion_sin_token_devuelve_401(client):
    respuesta = client.get("/configuracion-comision/")

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}
