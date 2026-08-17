from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.exceptions import CredencialesInvalidasError
from redcredit.domain.ports.password_hasher import PasswordHasher
from redcredit.domain.ports.usuario_repository import UsuarioRepository

# Hash Argon2 fijo de una password ficticia — nunca corresponde a un Usuario
# real. Se usa únicamente para que la rama "login desconocido" recorra el
# mismo costo computacional que "password incorrecta" (ambas llaman a
# hasher.verify) y no sea distinguible por timing, evitando enumeración de
# logins válidos.
_HASH_DUMMY_PARA_TIMING = (
    "$argon2id$v=19$m=65536,t=3,p=4$u0a80AxvsXlCp9/LW2prXg$eEY/9yqeCzGUM8Ljj8g4BlNjvc3tx0vXgwGg87oF+mc"
)


class AutenticarUsuario:
    """Caso de uso: valida login+password y devuelve el Usuario autenticado.

    No revela si el login existe o si la password es incorrecta — ambos casos
    de falla producen el mismo CredencialesInvalidasError, y ambos recorren
    el mismo costo de verificación (protección contra timing attacks).
    """

    def __init__(self, repositorio: UsuarioRepository, hasher: PasswordHasher) -> None:
        self._repositorio = repositorio
        self._hasher = hasher

    def ejecutar(self, login: str, password: str) -> Usuario:
        usuario = self._repositorio.get_by_login(login)

        if usuario is None:
            # Verificamos igual contra un hash fijo, aunque el resultado se
            # descarta: mantiene el costo comparable al caso "password
            # incorrecta" en vez de retornar de inmediato.
            self._hasher.verify(password, _HASH_DUMMY_PARA_TIMING)
            raise CredencialesInvalidasError()

        if not self._hasher.verify(password, usuario.password_hash):
            raise CredencialesInvalidasError()

        return usuario
