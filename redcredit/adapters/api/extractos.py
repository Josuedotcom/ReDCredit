from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from redcredit.adapters.api.auth import get_current_usuario
from redcredit.adapters.api.clientes import get_cliente_repository
from redcredit.adapters.api.creditos import get_credito_repository
from redcredit.adapters.export.exportador_extracto import ExportadorExtractoImpl
from redcredit.adapters.persistence.db import get_db
from redcredit.adapters.persistence.extracto_repository import SqlAlchemyExtractoRepository
from redcredit.application.gestion_extractos import GenerarExtracto, ListarHistorialExtractos
from redcredit.domain.entities.extracto_generado import ExtractoGenerado
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.ports.cliente_repository import ClienteRepository
from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.ports.extracto_repository import ExtractoRepository

router = APIRouter(prefix="/creditos/{credito_id}/extractos", tags=["extractos"])

# formato -> (media_type, extensión de archivo) -- usado para armar la respuesta
# streamed (Content-Disposition) una vez que GenerarExtracto ya validó el formato.
_RESPUESTA_POR_FORMATO = {
    "pdf": ("application/pdf", "pdf"),
    "excel": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "captura": ("image/png", "png"),
}


class ExtractoGeneradoResponse(BaseModel):
    id: int
    credito_id: int
    formato: str
    fecha_generacion: datetime
    snapshot_saldo: Decimal
    snapshot_cuotas_pagadas: int
    snapshot_cuotas_pendientes: int
    snapshot_proximo_vencimiento: date | None


def _a_response(extracto: ExtractoGenerado) -> ExtractoGeneradoResponse:
    return ExtractoGeneradoResponse(
        id=extracto.id,
        credito_id=extracto.credito_id,
        formato=extracto.formato,
        fecha_generacion=extracto.fecha_generacion,
        snapshot_saldo=extracto.snapshot_saldo,
        snapshot_cuotas_pagadas=extracto.snapshot_cuotas_pagadas,
        snapshot_cuotas_pendientes=extracto.snapshot_cuotas_pendientes,
        snapshot_proximo_vencimiento=extracto.snapshot_proximo_vencimiento,
    )


def get_extracto_repository(db: Session = Depends(get_db)) -> ExtractoRepository:
    return SqlAlchemyExtractoRepository(db)


# Sin estado, y las 3 librerías de renderizado (reportlab/openpyxl/Pillow) no
# necesitan una sesión de DB -- una sola instancia basta como dependencia.
def get_exportador_extracto() -> ExportadorExtractoImpl:
    return ExportadorExtractoImpl()


@router.post("/")
def generar_extracto(
    credito_id: int,
    formato: str,
    credito_repo: CreditoRepository = Depends(get_credito_repository),
    cliente_repo: ClienteRepository = Depends(get_cliente_repository),
    extracto_repo: ExtractoRepository = Depends(get_extracto_repository),
    exportador: ExportadorExtractoImpl = Depends(get_exportador_extracto),
    usuario: Usuario = Depends(get_current_usuario),
) -> StreamingResponse:
    """Genera un Extracto (PDF/Excel/Captura), lo persiste como ExtractoGenerado
    (snapshot congelado, AD-4) y transmite los bytes en la misma respuesta --
    el backend nunca los guarda en disco (Design Notes)."""
    caso_uso = GenerarExtracto(credito_repo, cliente_repo, extracto_repo, exportador)
    # FormatoExtractoInvalidoError / CreditoNoEncontradoError se propagan tal
    # cual -- tienen exception handlers centrales en main.py (422), mismo
    # patrón que las demás historias.
    archivo, _ = caso_uso.ejecutar(credito_id, formato)

    media_type, extension = _RESPUESTA_POR_FORMATO[formato]
    nombre_archivo = f"extracto_credito_{credito_id}.{extension}"
    return StreamingResponse(
        BytesIO(archivo),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'},
    )


@router.get("/", response_model=list[ExtractoGeneradoResponse])
def listar_historial_extractos(
    credito_id: int,
    credito_repo: CreditoRepository = Depends(get_credito_repository),
    extracto_repo: ExtractoRepository = Depends(get_extracto_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> list[ExtractoGeneradoResponse]:
    """Historial de ExtractoGenerado de un Credito (FR-19/FR-20) -- valores
    congelados, nunca recalculados (AD-4)."""
    caso_uso = ListarHistorialExtractos(credito_repo, extracto_repo)
    # CreditoNoEncontradoError se propaga tal cual -- ya tiene exception
    # handler central en main.py (422).
    extractos = caso_uso.ejecutar(credito_id)
    return [_a_response(extracto) for extracto in extractos]
