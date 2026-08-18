from fastapi import APIRouter, Depends
from pydantic import BaseModel

from redcredit.adapters.api.auth import get_current_usuario
from redcredit.adapters.api.creditos import get_credito_repository
from redcredit.application.gestion_tablero import ObtenerTablero
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.services.tablero import KpisTablero

router = APIRouter(prefix="/tablero", tags=["tablero"])


class TableroResponse(BaseModel):
    # Todo campo Decimal (dinero, ratios derivados de dinero, y también
    # dias_promedio_atraso aunque no sea dinero) serializado como string en el
    # límite HTTP/JSON, nunca number -- AD-5 se detiene en la frontera de
    # persistencia; acá es donde este endpoint la extiende explícitamente
    # (Code Map de la Historia 9), porque JSON no tiene tipo Decimal y un
    # float reintroduciría el error de redondeo que AD-5 existe para evitar.
    cartera_activa: str
    cartera_en_mora_monto: str
    cartera_en_mora_pct: str
    dias_promedio_atraso: str
    proximos_vencimientos_7_dias: int
    proximos_vencimientos_30_dias: int
    ganancias_mes_actual: str
    ganancias_acumulado: str
    creditos_por_estado: dict[str, int]
    desembolsado_mes_actual: str
    tasa_recuperacion: str


def _a_response(kpis: KpisTablero) -> TableroResponse:
    return TableroResponse(
        cartera_activa=str(kpis.cartera_activa),
        cartera_en_mora_monto=str(kpis.cartera_en_mora_monto),
        cartera_en_mora_pct=str(kpis.cartera_en_mora_pct),
        dias_promedio_atraso=str(kpis.dias_promedio_atraso),
        proximos_vencimientos_7_dias=kpis.proximos_vencimientos_7_dias,
        proximos_vencimientos_30_dias=kpis.proximos_vencimientos_30_dias,
        ganancias_mes_actual=str(kpis.ganancias_mes_actual),
        ganancias_acumulado=str(kpis.ganancias_acumulado),
        creditos_por_estado=kpis.creditos_por_estado,
        desembolsado_mes_actual=str(kpis.desembolsado_mes_actual),
        tasa_recuperacion=str(kpis.tasa_recuperacion),
    )


@router.get("/", response_model=TableroResponse)
def obtener_tablero(
    credito_repo: CreditoRepository = Depends(get_credito_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> TableroResponse:
    """Los 7 KPIs de la cartera (FR-21), en vivo -- ver Design Notes de la
    Historia 9 para por qué siempre recalcula el estado automático en vez de
    confiar en el `estado` guardado. Sin excepciones de dominio nuevas (Code
    Map): un portafolio vacío es un 200 con todo en 0, nunca un error."""
    caso_uso = ObtenerTablero(credito_repo)
    kpis = caso_uso.ejecutar()
    return _a_response(kpis)
