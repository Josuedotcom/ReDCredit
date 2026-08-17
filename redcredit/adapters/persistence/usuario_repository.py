from sqlalchemy import select
from sqlalchemy.orm import Session

from redcredit.domain.entities.usuario import Usuario
from redcredit.adapters.persistence.models import UsuarioModel


def _a_entidad(modelo: UsuarioModel) -> Usuario:
    return Usuario(
        id=modelo.id,
        nombre=modelo.nombre,
        login=modelo.login,
        password_hash=modelo.password_hash,
    )


class SqlAlchemyUsuarioRepository:
    """Implementación de UsuarioRepository (domain/ports) sobre Postgres/SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_login(self, login: str) -> Usuario | None:
        modelo = self._session.execute(
            select(UsuarioModel).where(UsuarioModel.login == login)
        ).scalar_one_or_none()
        return _a_entidad(modelo) if modelo is not None else None

    def get_by_id(self, usuario_id: int) -> Usuario | None:
        modelo = self._session.get(UsuarioModel, usuario_id)
        return _a_entidad(modelo) if modelo is not None else None

    def create(self, nombre: str, login: str, password_hash: str) -> Usuario:
        modelo = UsuarioModel(nombre=nombre, login=login, password_hash=password_hash)
        self._session.add(modelo)
        self._session.commit()
        self._session.refresh(modelo)
        return _a_entidad(modelo)
