from io import BytesIO
from typing import Callable

from openpyxl import Workbook
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

from redcredit.domain.ports.exportador_extracto import DatosExtracto

_ANCHO_CAPTURA = 800
_ALTO_CAPTURA = 500


def _lineas(datos: DatosExtracto) -> list[str]:
    """Mismo contenido resumen para las 3 renderizaciones (Design Notes: `captura`
    no es un screenshot de cliente, es un canvas con el mismo resumen que PDF/Excel)."""
    proximo = (
        datos.snapshot_proximo_vencimiento.isoformat()
        if datos.snapshot_proximo_vencimiento is not None
        else "N/A"
    )
    return [
        "Extracto de Crédito",
        f"Cliente: {datos.cliente_nombre}",
        f"Cédula: {datos.cliente_cedula}",
        f"Saldo pendiente: {datos.snapshot_saldo}",
        f"Cuotas pagadas: {datos.snapshot_cuotas_pagadas}",
        f"Cuotas pendientes: {datos.snapshot_cuotas_pendientes}",
        f"Próximo vencimiento: {proximo}",
    ]


class ExportadorExtractoImpl:
    """Implementación de ExportadorExtracto (domain/ports) -- un renderer
    privado por formato, dispatched por un dict keyed en `formato` (Code Map).
    `formato` ya llegó validado desde GenerarExtracto; este adapter no lo
    vuelve a validar."""

    def __init__(self) -> None:
        self._renderers: dict[str, Callable[[DatosExtracto], bytes]] = {
            "pdf": self._a_pdf,
            "excel": self._a_excel,
            "captura": self._a_captura,
        }

    def generar(self, datos: DatosExtracto, formato: str) -> bytes:
        return self._renderers[formato](datos)

    def _a_pdf(self, datos: DatosExtracto) -> bytes:
        buffer = BytesIO()
        doc = canvas.Canvas(buffer, pagesize=LETTER)
        _, alto_pagina = LETTER
        y = alto_pagina - 72
        for linea in _lineas(datos):
            doc.drawString(72, y, linea)
            y -= 20
        doc.showPage()
        doc.save()
        return buffer.getvalue()

    def _a_excel(self, datos: DatosExtracto) -> bytes:
        workbook = Workbook()
        hoja = workbook.active
        hoja.title = "Extracto"
        for fila, linea in enumerate(_lineas(datos), start=1):
            hoja.cell(row=fila, column=1, value=linea)
        buffer = BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()

    def _a_captura(self, datos: DatosExtracto) -> bytes:
        imagen = Image.new("RGB", (_ANCHO_CAPTURA, _ALTO_CAPTURA), color="white")
        trazo = ImageDraw.Draw(imagen)
        y = 20
        for linea in _lineas(datos):
            trazo.text((20, y), linea, fill="black")
            y += 30
        buffer = BytesIO()
        imagen.save(buffer, format="PNG")
        return buffer.getvalue()
