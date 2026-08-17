class DominioError(Exception):
    """Base para todas las excepciones de dominio (AD-7)."""


class CredencialesInvalidasError(DominioError):
    """Login desconocido o password incorrecta.

    Mensaje siempre genérico: nunca revela cuál de los dos campos falló.
    """


class NoAutenticadoError(DominioError):
    """Falta el header Authorization, o el token es inválido/expiró."""
