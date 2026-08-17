from typing import Protocol

from redcredit.domain.entities.usuario import Usuario


class UsuarioRepository(Protocol):
    """Puerto de persistencia para Usuario. Implementado en adapters/persistence/."""

    def get_by_login(self, login: str) -> Usuario | None:
        """Devuelve el Usuario con ese login, o None si no existe."""
        ...

    def get_by_id(self, usuario_id: int) -> Usuario | None:
        """Devuelve el Usuario con ese id, o None si no existe.

        Usado por get_current_usuario (adapters/api/auth.py) para resolver
        el Usuario del token en cada request autenticado (AD-6).
        """
        ...

    def create(self, nombre: str, login: str, password_hash: str) -> Usuario:
        """Crea un Usuario nuevo y devuelve la entidad con su id asignado."""
        ...
