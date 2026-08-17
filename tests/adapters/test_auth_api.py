import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient

from redcredit.adapters.api.auth import get_password_hasher, get_usuario_repository
from redcredit.adapters.api.main import app
from redcredit.adapters.auth.jwt import crear_token
from redcredit.domain.entities.usuario import Usuario

USUARIO = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")


class FakeUsuarioRepository:
    def __init__(self, usuarios: list[Usuario]) -> None:
        self._por_login = {u.login: u for u in usuarios}
        self._por_id = {u.id: u for u in usuarios}

    def get_by_login(self, login: str) -> Usuario | None:
        return self._por_login.get(login)

    def get_by_id(self, usuario_id: int) -> Usuario | None:
        return self._por_id.get(usuario_id)

    def create(self, nombre: str, login: str, password_hash: str) -> Usuario:
        usuario = Usuario(id=len(self._por_id) + 1, nombre=nombre, login=login, password_hash=password_hash)
        self._por_login[login] = usuario
        self._por_id[usuario.id] = usuario
        return usuario


class FakePasswordHasher:
    def hash(self, password: str) -> str:
        return f"hash-de-{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == "hash-de-correcta" and password == "correcta"


@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository([USUARIO])
    app.dependency_overrides[get_password_hasher] = lambda: FakePasswordHasher()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_login_correcto_devuelve_200_con_jwt(client: TestClient):
    respuesta = client.post("/auth/login", json={"login": "ana", "password": "correcta"})

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert "access_token" in cuerpo
    assert cuerpo["token_type"] == "bearer"
    # el token debe decodificar al usuario correcto
    payload = pyjwt.decode(cuerpo["access_token"], options={"verify_signature": False})
    assert payload["sub"] == "1"


def test_login_password_incorrecta_devuelve_401_generico(client: TestClient):
    respuesta = client.post("/auth/login", json={"login": "ana", "password": "mala"})

    assert respuesta.status_code == 401
    assert respuesta.json() == {
        "error": {"code": "credenciales_invalidas", "message": "Credenciales inválidas"}
    }


def test_login_desconocido_devuelve_mismo_401_generico(client: TestClient):
    respuesta = client.post("/auth/login", json={"login": "no-existe", "password": "correcta"})

    assert respuesta.status_code == 401
    assert respuesta.json() == {
        "error": {"code": "credenciales_invalidas", "message": "Credenciales inválidas"}
    }


def test_password_hash_nunca_aparece_en_la_respuesta(client: TestClient):
    respuesta = client.post("/auth/login", json={"login": "ana", "password": "correcta"})

    assert "hash-de-correcta" not in respuesta.text
    assert "password_hash" not in respuesta.json()


def test_ruta_protegida_sin_token_devuelve_401_envelope(client: TestClient):
    respuesta = client.get("/auth/me")

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


def test_ruta_protegida_con_token_invalido_devuelve_401_envelope(client: TestClient):
    respuesta = client.get("/auth/me", headers={"Authorization": "Bearer token-invalido"})

    assert respuesta.status_code == 401
    assert respuesta.json() == {"error": {"code": "no_autenticado", "message": "No autenticado"}}


def test_ruta_protegida_con_token_valido_devuelve_usuario_sin_password_hash(client: TestClient):
    token = crear_token(USUARIO.id)

    respuesta = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo == {"id": 1, "nombre": "Ana", "login": "ana"}
    assert "password_hash" not in cuerpo
