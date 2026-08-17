from datetime import datetime, timedelta, timezone

import jwt
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRET_INSEGURO_POR_DEFECTO = "dev-secret-change-me"


class _JWTSettings(BaseSettings):
    """Config de JWT leída de variables de entorno (JWT_SECRET obligatoria en prod)."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    jwt_secret: str = _SECRET_INSEGURO_POR_DEFECTO
    jwt_algorithm: str = "HS256"
    # Sin refresh endpoint (fuera de alcance de esta historia): un único token
    # de vida larga es aceptable por ahora. Ver Boundaries & Constraints > Never.
    jwt_expire_minutes: int = 60 * 24 * 30  # 30 días
    # Debe setearse explícitamente (JWT_DEV_MODE=true) para permitir el
    # secret por defecto — solo para desarrollo local/tests.
    jwt_dev_mode: bool = False

    @model_validator(mode="after")
    def _rechazar_secret_por_defecto_fuera_de_dev_mode(self) -> "_JWTSettings":
        if self.jwt_secret == _SECRET_INSEGURO_POR_DEFECTO and not self.jwt_dev_mode:
            raise RuntimeError(
                "JWT_SECRET no está configurado: cualquiera que conozca el valor "
                "por defecto podría forjar tokens válidos (AD-6). Configurá la "
                "variable de entorno JWT_SECRET con un valor real, o "
                "JWT_DEV_MODE=true explícitamente si esto es desarrollo local."
            )
        return self


_settings = _JWTSettings()


def crear_token(usuario_id: int) -> str:
    """Genera un JWT firmado que identifica a `usuario_id`."""
    ahora = datetime.now(timezone.utc)
    payload = {
        "sub": str(usuario_id),
        "iat": ahora,
        "exp": ahora + timedelta(minutes=_settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, _settings.jwt_secret, algorithm=_settings.jwt_algorithm)


def decodificar_token(token: str) -> int:
    """Decodifica un JWT y devuelve el usuario_id que contiene.

    Lanza jwt.PyJWTError (o una subclase, ej. ExpiredSignatureError,
    InvalidTokenError) si el token es inválido, está vencido, fue alterado,
    o el claim `sub` falta / no es un entero válido — todos los casos caen
    en la misma jerarquía de excepción para que el llamador (get_current_usuario)
    los trate de forma uniforme como token inválido.
    """
    payload = jwt.decode(token, _settings.jwt_secret, algorithms=[_settings.jwt_algorithm])

    sub = payload.get("sub")
    if sub is None:
        raise jwt.InvalidTokenError("token sin claim 'sub'")

    try:
        return int(sub)
    except (TypeError, ValueError) as exc:
        raise jwt.InvalidTokenError("claim 'sub' no es un usuario_id válido") from exc
