from typing import Protocol

from redcredit.domain.entities.credito import Credito
from redcredit.domain.entities.cuota_programada import CuotaProgramada


class CreditoRepository(Protocol):
    """Puerto de persistencia para Credito. Implementado en adapters/persistence/."""

    def get_by_id(self, credito_id: int) -> Credito | None:
        """Devuelve el Credito con ese id, o None si no existe."""
        ...

    def create(self, credito: Credito, cuotas_programadas: list[CuotaProgramada]) -> Credito:
        """Inserta el Credito y todo su Cronograma (CuotaProgramada) en una sola
        transacción atómica (AD-2) -- nunca deja un Credito a medio crear con
        un Cronograma incompleto o ausente. Devuelve el Credito con su id real."""
        ...

    def list_by_cliente(self, cliente_id: int) -> list[Credito]:
        """Historial completo de Creditos de un Cliente (PRD FR-4, prometido en
        la Historia 2 y entregado acá porque Credito recién existe desde esta
        historia)."""
        ...
