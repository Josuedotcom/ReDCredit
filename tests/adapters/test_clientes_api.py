import pytest
from fastapi.testclient import TestClient

from redcredit.adapters.api.auth import get_usuario_repository
from redcredit.adapters.api.clientes import get_cliente_repository
from redcredit.adapters.api.main import app
from redcredit.adapters.auth.jwt import crear_token
from redcredit.domain.entities.cliente import Cliente
from redcredit.domain.entities.usuario import Usuario

USUARIO = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")

CLIENTE_EXISTENTE = Cliente(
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
    nombre_apellidos="Bruno Gómez",
    cedula="001-2222222-2",
    direccion="Calle 2",
    telefono="809-555-0002",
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
    """Fake en memoria: replica el contrato de SqlAlchemyClienteRepository."""

    def __init__(self, clientes: list[Cliente] | None = None) -> None:
        self._por_id = {c.id: c for c in (clientes or [])}
        self._siguiente_id = max(self._por_id, default=0) + 1

    def get_by_id(self, cliente_id: int) -> Cliente | None:
        return self._por_id.get(cliente_id)

    def get_by_cedula(self, cedula: str) -> Cliente | None:
        return next((c for c in self._por_id.values() if c.cedula == cedula), None)

    def search(self, query: str) -> list[Cliente]:
        q = query.lower()
        return [
            c
            for c in self._por_id.values()
            if q in c.nombre_apellidos.lower() or q in c.cedula.lower()
        ]

    def create(self, nombre_apellidos: str, cedula: str, direccion: str, telefono: str) -> Cliente:
        cliente_id = self._siguiente_id
        self._siguiente_id += 1
        cliente = Cliente(
            id=cliente_id,
            codigo=f"CLI-{cliente_id:05d}",
            nombre_apellidos=nombre_apellidos,
            cedula=cedula,
            direccion=direccion,
            telefono=telefono,
        )
        self._por_id[cliente_id] = cliente
        return cliente

    def update(
        self, cliente_id: int, nombre_apellidos: str, cedula: str, direccion: str, telefono: str
    ) -> Cliente | None:
        existente = self._por_id.get(cliente_id)
        if existente is None:
            return None
        actualizado = Cliente(
            id=cliente_id,
            codigo=existente.codigo,
            nombre_apellidos=nombre_apellidos,
            cedula=cedula,
            direccion=direccion,
            telefono=telefono,
        )
        self._por_id[cliente_id] = actualizado
        return actualizado


@pytest.fixture
def cliente_repo() -> FakeClienteRepository:
    return FakeClienteRepository([CLIENTE_EXISTENTE, OTRO_CLIENTE])


@pytest.fixture
def client(cliente_repo: FakeClienteRepository) -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_cliente_repository] = lambda: cliente_repo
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


def test_crear_cliente_valido_devuelve_201_con_codigo_generado(client, auth_headers):
    respuesta = client.post(
        "/clientes/",
        json={
            "nombre_apellidos": "Carla Ruiz",
            "cedula": "001-3333333-3",
            "direccion": "Calle 3",
            "telefono": "809-555-0003",
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["codigo"] == "CLI-00003"
    assert cuerpo["nombre_apellidos"] == "Carla Ruiz"


def test_crear_cliente_con_cedula_duplicada_devuelve_409(client, auth_headers):
    respuesta = client.post(
        "/clientes/",
        json={
            "nombre_apellidos": "Otro Nombre",
            "cedula": CLIENTE_EXISTENTE.cedula,
            "direccion": "Calle X",
            "telefono": "809-555-9999",
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 409
    assert respuesta.json() == {
        "error": {"code": "cedula_duplicada", "message": "Ya existe un cliente con esa cédula"}
    }


def test_crear_cliente_sin_token_devuelve_401(client):
    respuesta = client.post(
        "/clientes/",
        json={
            "nombre_apellidos": "Carla Ruiz",
            "cedula": "001-3333333-3",
            "direccion": "Calle 3",
            "telefono": "809-555-0003",
        },
    )

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


# --- Edit ---


def test_editar_cliente_valido_devuelve_200_con_cliente_actualizado(client, auth_headers):
    respuesta = client.put(
        f"/clientes/{CLIENTE_EXISTENTE.id}",
        json={
            "nombre_apellidos": "Ana Pérez de López",
            "cedula": CLIENTE_EXISTENTE.cedula,
            "direccion": "Calle 1 Nueva",
            "telefono": "809-555-0099",
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["nombre_apellidos"] == "Ana Pérez de López"
    assert cuerpo["codigo"] == CLIENTE_EXISTENTE.codigo


def test_editar_cliente_ignora_codigo_en_el_body(client, auth_headers):
    """El schema de edición no acepta codigo -- si se envía, no tiene efecto."""
    respuesta = client.put(
        f"/clientes/{CLIENTE_EXISTENTE.id}",
        json={
            "codigo": "CLI-99999",
            "nombre_apellidos": CLIENTE_EXISTENTE.nombre_apellidos,
            "cedula": CLIENTE_EXISTENTE.cedula,
            "direccion": CLIENTE_EXISTENTE.direccion,
            "telefono": CLIENTE_EXISTENTE.telefono,
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 200
    assert respuesta.json()["codigo"] == CLIENTE_EXISTENTE.codigo


def test_editar_cliente_con_cedula_de_otro_cliente_devuelve_409(client, auth_headers):
    respuesta = client.put(
        f"/clientes/{CLIENTE_EXISTENTE.id}",
        json={
            "nombre_apellidos": CLIENTE_EXISTENTE.nombre_apellidos,
            "cedula": OTRO_CLIENTE.cedula,
            "direccion": CLIENTE_EXISTENTE.direccion,
            "telefono": CLIENTE_EXISTENTE.telefono,
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 409
    assert respuesta.json() == {
        "error": {"code": "cedula_duplicada", "message": "Ya existe un cliente con esa cédula"}
    }


def test_editar_cliente_con_id_desconocido_devuelve_404(client, auth_headers):
    respuesta = client.put(
        "/clientes/9999",
        json={
            "nombre_apellidos": "Nadie",
            "cedula": "000-0000000-0",
            "direccion": "Calle Z",
            "telefono": "809-555-0000",
        },
        headers=auth_headers,
    )

    assert respuesta.status_code == 404
    assert respuesta.json() == {
        "error": {"code": "cliente_no_encontrado", "message": "Cliente no encontrado"}
    }


def test_editar_cliente_sin_token_devuelve_401(client):
    respuesta = client.put(
        f"/clientes/{CLIENTE_EXISTENTE.id}",
        json={
            "nombre_apellidos": CLIENTE_EXISTENTE.nombre_apellidos,
            "cedula": CLIENTE_EXISTENTE.cedula,
            "direccion": CLIENTE_EXISTENTE.direccion,
            "telefono": CLIENTE_EXISTENTE.telefono,
        },
    )

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


# --- Search ---


def test_buscar_clientes_por_substring_parcial_sin_distinguir_mayusculas(client, auth_headers):
    respuesta = client.get("/clientes/", params={"q": "PÉREZ".lower()[:4]}, headers=auth_headers)

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert any(c["id"] == CLIENTE_EXISTENTE.id for c in cuerpo)
    assert all(c["id"] != OTRO_CLIENTE.id for c in cuerpo)


def test_buscar_clientes_sin_token_devuelve_401(client):
    respuesta = client.get("/clientes/", params={"q": "ana"})

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}
