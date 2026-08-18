from typing import Protocol

from redcredit.domain.entities.extracto_generado import ExtractoGenerado


class ExtractoRepository(Protocol):
    """Puerto de persistencia para ExtractoGenerado. Implementado en
    adapters/persistence/. Entidad ligera (AD-4), su propio repositorio --
    sin requisito de atomicidad con CreditoRepository."""

    def create(self, extracto: ExtractoGenerado) -> ExtractoGenerado:
        """Inserta el ExtractoGenerado y devuelve la entidad con su id/fecha_generacion
        reales asignados por la DB."""
        ...

    def list_by_credito(self, credito_id: int) -> list[ExtractoGenerado]:
        """Historial completo de ExtractoGenerado de un Credito (FR-19/FR-20).
        Un credito_id sin ningún Extracto generado todavía devuelve una lista
        vacía (nunca lanza)."""
        ...
