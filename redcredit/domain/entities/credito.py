from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class Credito:
    """Préstamo otorgado a un Cliente, con cuota fija calculada por amortización
    francesa (PMT) y snapshot de la ConfiguracionComision vigente al crearse.

    `id` en una instancia todavía no persistida es un placeholder (0) -- igual
    que `codigo=""` en ClienteModel.create -- el valor real lo asigna la base
    de datos (ver SqlAlchemyCreditoRepository.create).
    """

    id: int
    cliente_id: int
    fecha_credito: date
    modalidad: str
    monto_prestado: Decimal
    tasa_interes: Decimal
    tasa_cobros_admin: Decimal
    cuotas: int
    valor_cuota: Decimal
    pct_mora: Decimal
    dias_gracia: int
    estado: str
    # None salvo en un refinanciamiento (Story 7) -- esta historia nunca lo asigna.
    credito_anterior_id: int | None
    # Snapshot de ConfiguracionComision vigente al momento de crearse (FR-8) --
    # nunca una FK, así una versión posterior de la config nunca altera este Credito.
    pct_seguro_aplicado: Decimal
    pct_gestion_cupo_aplicado: Decimal
    pct_gestion_admin_aplicado: Decimal
    creado_por_usuario_id: int
    # Placeholder (datetime.min) antes de persistir -- igual que id=0; el valor
    # real lo asigna la base de datos (server_default), ver SqlAlchemyCreditoRepository.
    creado_en: datetime
    # Auditoría del cambio manual a REFINANCIADO/INACTIVO (Story 7, FR-16/FR-23) --
    # None mientras el estado sigue siendo uno de los 3 automáticos
    # (ACTIVO/ATRASADO/TERMINADO); el motor automático nunca los toca (Boundaries
    # & Constraints). Default None para no forzar a cada construcción existente
    # de Credito (Historias 4-6) a pasarlos explícitamente.
    estado_modificado_por_usuario_id: int | None = None
    estado_modificado_en: datetime | None = None
