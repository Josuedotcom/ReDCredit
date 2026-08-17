from typing import Protocol


class PasswordHasher(Protocol):
    """Puerto de hashing de contraseñas. Implementado en adapters/auth/ (Argon2)."""

    def hash(self, password: str) -> str:
        """Devuelve el hash de la contraseña en texto plano."""
        ...

    def verify(self, password: str, password_hash: str) -> bool:
        """True si `password` corresponde a `password_hash`, False en caso contrario."""
        ...
