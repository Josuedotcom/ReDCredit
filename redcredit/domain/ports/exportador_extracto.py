from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class DatosExtracto:
    """Lo exacto que un renderer necesita para dibujar un Extracto -- desacoplado
    a propósito del `ExtractoGenerado` con forma de fila de DB (sin id,
    credito_id, formato ni fecha_generacion): un adapter/export/ nunca debería
    tener que conocer esos detalles de persistencia para renderizar."""

    cliente_nombre: str
    cliente_cedula: str
    snapshot_saldo: Decimal
    snapshot_cuotas_pagadas: int
    snapshot_cuotas_pendientes: int
    snapshot_proximo_vencimiento: date | None


class ExportadorExtracto(Protocol):
    """Puerto de renderizado para Extracto. Implementado en adapters/export/.
    `formato` ya fue validado como uno de {pdf, excel, captura} por
    GenerarExtracto antes de llegar acá -- este puerto no vuelve a validarlo."""

    def generar(self, datos: DatosExtracto, formato: str) -> bytes:
        """Renderiza `datos` en el formato pedido y devuelve los bytes del
        archivo -- nunca se persisten en disco (Design Notes: streaming-only)."""
        ...
