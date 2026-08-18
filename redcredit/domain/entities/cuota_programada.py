from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class CuotaProgramada:
    """Una fila del Cronograma de un Credito -- AD-2 exige que el Cronograma
    completo se genere de forma eager, atómica junto con el Credito.

    `id`/`credito_id` en una instancia todavía no persistida son placeholders
    (0) -- ver Credito.id para el mismo patrón.
    """

    id: int
    credito_id: int
    numero_cuota: int
    fecha_vencimiento: date
    monto_esperado: Decimal
