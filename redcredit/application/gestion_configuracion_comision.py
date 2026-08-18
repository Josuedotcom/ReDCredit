from decimal import Decimal

from redcredit.domain.entities.configuracion_comision import ConfiguracionComision
from redcredit.domain.exceptions import ComisionInvalidaError
from redcredit.domain.ports.configuracion_comision_repository import ConfiguracionComisionRepository


class CrearConfiguracionComision:
    """Caso de uso: crea una nueva versión de ConfiguracionComision.

    Append-only (AD-3): nunca edita una versión existente, solo inserta.
    El rango [0, 100] de cada porcentaje ya lo valida Pydantic en el adapter
    (adapters/api/configuracion_comision.py) -- aquí solo se valida la regla
    de negocio que Pydantic no puede expresar: que los tres sumen exactamente 100.
    """

    def __init__(self, repositorio: ConfiguracionComisionRepository) -> None:
        self._repositorio = repositorio

    def ejecutar(
        self,
        pct_seguro: Decimal,
        pct_gestion_cupo: Decimal,
        pct_gestion_admin: Decimal,
        creado_por_usuario_id: int,
    ) -> ConfiguracionComision:
        if pct_seguro + pct_gestion_cupo + pct_gestion_admin != Decimal("100"):
            raise ComisionInvalidaError()

        return self._repositorio.create(
            pct_seguro, pct_gestion_cupo, pct_gestion_admin, creado_por_usuario_id
        )
