import pytest

from redcredit.application.autenticar_usuario import AutenticarUsuario
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.exceptions import CredencialesInvalidasError

USUARIO_EXISTENTE = Usuario(id=1, nombre="Ana", login="ana", password_hash="hash-de-correcta")


class FakeUsuarioRepository:
    """Fake en memoria: get_by_login / create, sin DB (I/O matrix a nivel use case)."""

    def __init__(self, usuarios: list[Usuario] | None = None) -> None:
        self._usuarios = {u.login: u for u in (usuarios or [])}

    def get_by_login(self, login: str) -> Usuario | None:
        return self._usuarios.get(login)

    def create(self, nombre: str, login: str, password_hash: str) -> Usuario:
        usuario = Usuario(id=len(self._usuarios) + 1, nombre=nombre, login=login, password_hash=password_hash)
        self._usuarios[login] = usuario
        return usuario


class FakePasswordHasher:
    """Fake determinístico: 'correcta' es la única password válida para cualquier hash."""

    def hash(self, password: str) -> str:
        return f"hash-de-{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        return password_hash == "hash-de-correcta" and password == "correcta"


@pytest.fixture
def repo() -> FakeUsuarioRepository:
    return FakeUsuarioRepository([USUARIO_EXISTENTE])


@pytest.fixture
def hasher() -> FakePasswordHasher:
    return FakePasswordHasher()


def test_login_correcto_devuelve_usuario(repo, hasher):
    caso_uso = AutenticarUsuario(repo, hasher)

    usuario = caso_uso.ejecutar("ana", "correcta")

    assert usuario == USUARIO_EXISTENTE


def test_password_incorrecta_lanza_credenciales_invalidas(repo, hasher):
    caso_uso = AutenticarUsuario(repo, hasher)

    with pytest.raises(CredencialesInvalidasError):
        caso_uso.ejecutar("ana", "incorrecta")


def test_login_desconocido_lanza_credenciales_invalidas(repo, hasher):
    caso_uso = AutenticarUsuario(repo, hasher)

    with pytest.raises(CredencialesInvalidasError):
        caso_uso.ejecutar("no-existe", "correcta")


def test_mensaje_no_distingue_login_desconocido_de_password_incorrecta(repo, hasher):
    """Ambos casos deben producir la MISMA excepción (mismo mensaje genérico aguas
    arriba) — nunca se debe poder distinguir cuál campo falló."""
    caso_uso = AutenticarUsuario(repo, hasher)

    with pytest.raises(CredencialesInvalidasError) as exc_login_desconocido:
        caso_uso.ejecutar("no-existe", "correcta")

    with pytest.raises(CredencialesInvalidasError) as exc_password_incorrecta:
        caso_uso.ejecutar("ana", "incorrecta")

    assert str(exc_login_desconocido.value) == str(exc_password_incorrecta.value)
