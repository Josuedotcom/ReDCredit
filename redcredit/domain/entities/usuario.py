from dataclasses import dataclass


@dataclass(frozen=True)
class Usuario:
    """Identidad autenticable del sistema. Sin roles ni permisos (Non-Goal del PRD)."""

    id: int
    nombre: str
    login: str
    password_hash: str
