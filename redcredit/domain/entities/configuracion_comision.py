from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class ConfiguracionComision:
    """Snapshot versionado y append-only de los porcentajes de comisión (AD-3).

    No hay operación de "editar": cada cambio crea una fila nueva con su propia
    vigente_desde. Credito (Story 4) copia estos porcentajes al crearse -- nunca
    referencia esta entidad por FK, así una versión posterior nunca altera un
    Credito ya creado.
    """

    id: int
    pct_seguro: Decimal
    pct_gestion_cupo: Decimal
    pct_gestion_admin: Decimal
    vigente_desde: datetime
    activo: bool
    creado_por_usuario_id: int
