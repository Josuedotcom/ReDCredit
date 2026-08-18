from sqlalchemy import select
from sqlalchemy.orm import Session

from redcredit.adapters.persistence.models import ExtractoGeneradoModel
from redcredit.domain.entities.extracto_generado import ExtractoGenerado


def _a_entidad(modelo: ExtractoGeneradoModel) -> ExtractoGenerado:
    return ExtractoGenerado(
        id=modelo.id,
        credito_id=modelo.credito_id,
        formato=modelo.formato,
        fecha_generacion=modelo.fecha_generacion,
        snapshot_saldo=modelo.snapshot_saldo,
        snapshot_cuotas_pagadas=modelo.snapshot_cuotas_pagadas,
        snapshot_cuotas_pendientes=modelo.snapshot_cuotas_pendientes,
        snapshot_proximo_vencimiento=modelo.snapshot_proximo_vencimiento,
    )


class SqlAlchemyExtractoRepository:
    """Implementación de ExtractoRepository (domain/ports) sobre Postgres/SQLAlchemy.
    Entidad ligera (AD-4) -- sin ninguna dependencia de SqlAlchemyCreditoRepository,
    su propia transacción de commit."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(self, extracto: ExtractoGenerado) -> ExtractoGenerado:
        modelo = ExtractoGeneradoModel(
            credito_id=extracto.credito_id,
            formato=extracto.formato,
            snapshot_saldo=extracto.snapshot_saldo,
            snapshot_cuotas_pagadas=extracto.snapshot_cuotas_pagadas,
            snapshot_cuotas_pendientes=extracto.snapshot_cuotas_pendientes,
            snapshot_proximo_vencimiento=extracto.snapshot_proximo_vencimiento,
        )
        self._session.add(modelo)
        self._session.commit()
        self._session.refresh(modelo)
        return _a_entidad(modelo)

    def list_by_credito(self, credito_id: int) -> list[ExtractoGenerado]:
        modelos = self._session.scalars(
            select(ExtractoGeneradoModel)
            .where(ExtractoGeneradoModel.credito_id == credito_id)
            .order_by(ExtractoGeneradoModel.id)
        )
        return [_a_entidad(modelo) for modelo in modelos]
