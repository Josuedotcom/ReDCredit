import jwt as pyjwt
from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy.orm import Session

from redcredit.adapters.auth.argon2_hasher import Argon2Hasher
from redcredit.adapters.auth.jwt import crear_token, decodificar_token
from redcredit.adapters.persistence.db import get_db
from redcredit.adapters.persistence.usuario_repository import SqlAlchemyUsuarioRepository
from redcredit.application.autenticar_usuario import AutenticarUsuario
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.exceptions import NoAutenticadoError
from redcredit.domain.ports.usuario_repository import UsuarioRepository

router = APIRouter(prefix="/auth", tags=["auth"])

# auto_error=False: si falta el header, dejamos que get_current_usuario lo
# traduzca a NoAutenticadoError -> 401 vía el exception handler central,
# en vez del 403 por defecto de HTTPBearer (AD-7).
_bearer_scheme = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    login: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UsuarioResponse(BaseModel):
    """Nunca incluye password_hash — ver Boundaries & Constraints."""

    id: int
    nombre: str
    login: str


def get_usuario_repository(db: Session = Depends(get_db)) -> UsuarioRepository:
    return SqlAlchemyUsuarioRepository(db)


def get_password_hasher() -> Argon2Hasher:
    return Argon2Hasher()


@router.post("/login", response_model=LoginResponse)
def login(
    credenciales: LoginRequest,
    repo: UsuarioRepository = Depends(get_usuario_repository),
    hasher: Argon2Hasher = Depends(get_password_hasher),
) -> LoginResponse:
    caso_uso = AutenticarUsuario(repo, hasher)
    # CredencialesInvalidasError se propaga tal cual — el exception handler
    # central en main.py la traduce al envelope {error: {code, message}} (AD-7).
    usuario = caso_uso.ejecutar(credenciales.login, credenciales.password)
    token = crear_token(usuario.id)
    return LoginResponse(access_token=token)


def get_current_usuario(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    repo: UsuarioRepository = Depends(get_usuario_repository),
) -> Usuario:
    """Dependencia reutilizable para rutas protegidas (AD-6).

    Resuelve el Usuario autenticado a partir del JWT del header Authorization.
    Firma estable: Usuario, o lanza NoAutenticadoError -> 401 vía el exception
    handler central. Futuras historias (Story 4+) importan esta dependencia
    directo para atribuir cada escritura al Usuario que la hizo.
    """
    if credentials is None:
        raise NoAutenticadoError()

    try:
        usuario_id = decodificar_token(credentials.credentials)
    except pyjwt.PyJWTError:
        raise NoAutenticadoError() from None

    usuario = repo.get_by_id(usuario_id)
    if usuario is None:
        raise NoAutenticadoError()

    return usuario


@router.get("/me", response_model=UsuarioResponse)
def me(usuario: Usuario = Depends(get_current_usuario)) -> UsuarioResponse:
    """Ruta protegida mínima para ejercitar get_current_usuario end-to-end."""
    return UsuarioResponse(id=usuario.id, nombre=usuario.nombre, login=usuario.login)
