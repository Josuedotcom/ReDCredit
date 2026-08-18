from decimal import Decimal
from typing import Protocol

from redcredit.domain.entities.configuracion_comision import ConfiguracionComision


class ConfiguracionComisionRepository(Protocol):
    """Puerto de persistencia para ConfiguracionComision. Implementado en adapters/persistence/."""

    def get_vigente(self) -> ConfiguracionComision | None:
        """Devuelve la versión más reciente (mayor vigente_desde), o None si
        no existe ninguna todavía."""
        ...

    def create(
        self,
        pct_seguro: Decimal,
        pct_gestion_cupo: Decimal,
        pct_gestion_admin: Decimal,
        creado_por_usuario_id: int,
    ) -> ConfiguracionComision:
        """Inserta una nueva versión -- nunca sobrescribe ni elimina una
        anterior (AD-3, append-only). vigente_desde se asigna en el momento
        de la inserción."""
        ...
