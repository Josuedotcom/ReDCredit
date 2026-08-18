class DominioError(Exception):
    """Base para todas las excepciones de dominio (AD-7)."""


class CredencialesInvalidasError(DominioError):
    """Login desconocido o password incorrecta.

    Mensaje siempre genérico: nunca revela cuál de los dos campos falló.
    """


class NoAutenticadoError(DominioError):
    """Falta el header Authorization, o el token es inválido/expiró."""


class CedulaDuplicadaError(DominioError):
    """Ya existe un Cliente con esa cédula (en create, o en edit hacia una
    cédula que pertenece a otro Cliente)."""


class ClienteNoEncontradoError(DominioError):
    """No existe ningún Cliente con el id solicitado (edit hacia un id inexistente)."""
