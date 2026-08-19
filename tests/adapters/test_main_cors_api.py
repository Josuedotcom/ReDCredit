import pytest
from fastapi.testclient import TestClient

from redcredit.adapters.api.auth import get_password_hasher, get_usuario_repository
from redcredit.adapters.api.main import app

DEV_ORIGIN = "http://localhost:5173"
ORIGEN_NO_PERMITIDO = "https://redcredit-prod-falso.onrender.com"


class FakeUsuarioRepository:
    def get_by_login(self, login: str):
        return None

    def get_by_id(self, usuario_id: int):
        return None

    def create(self, nombre: str, login: str, password_hash: str):
        raise NotImplementedError


class FakePasswordHasher:
    def hash(self, password: str) -> str:
        return password

    def verify(self, password: str, password_hash: str) -> bool:
        return False


@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides[get_usuario_repository] = lambda: FakeUsuarioRepository()
    app.dependency_overrides[get_password_hasher] = lambda: FakePasswordHasher()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_cors_headers_presentes_para_origen_de_desarrollo_permitido(client: TestClient):
    # `main.py` habilita CORS solo para los orígenes de desarrollo de Vite
    # (ver ARCHITECTURE-SPINE.md > Consistency Conventions > CORS).
    respuesta = client.get("/auth/me", headers={"Origin": DEV_ORIGIN})

    assert respuesta.headers.get("access-control-allow-origin") == DEV_ORIGIN
    assert respuesta.headers.get("access-control-allow-credentials") == "true"


def test_cors_headers_ausentes_para_origen_no_permitido(client: TestClient):
    # Enforza la garantía que el propio comentario de main.py reclama: "en
    # producción el origen de Render nunca aparece en esta lista", así que
    # un request cross-origin real desde un origen no listado nunca recibe
    # el header que le permitiría al navegador leer la respuesta.
    respuesta = client.get("/auth/me", headers={"Origin": ORIGEN_NO_PERMITIDO})

    assert "access-control-allow-origin" not in respuesta.headers
