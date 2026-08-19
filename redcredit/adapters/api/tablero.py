from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from redcredit.adapters.api.auth import get_current_usuario
from redcredit.adapters.api.clientes import get_cliente_repository
from redcredit.adapters.api.creditos import get_credito_repository
from redcredit.application.gestion_tablero import ObtenerProximasCuotas, ObtenerTablero
from redcredit.domain.entities.usuario import Usuario
from redcredit.domain.ports.cliente_repository import ClienteRepository
from redcredit.domain.ports.credito_repository import CreditoRepository
from redcredit.domain.services.tablero import _VENTANA_CORTA_DIAS, CuotaProxima, KpisTablero

router = APIRouter(prefix="/tablero", tags=["tablero"])

# Historia 11: tope defensivo para el query param `dias` -- no está atado a
# ninguna regla de negocio (a diferencia de _VENTANA_CORTA_DIAS, el default),
# solo evita que un caller pida una ventana sin límite.
_DIAS_VENTANA_MAXIMO = 90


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


class ProximaCuotaResponse(BaseModel):
    # monto_esperado serializado como string, nunca number -- AD-5, mismo
    # motivo que TableroResponse arriba.
    credito_id: int
    cliente_id: int
    cliente_nombre: str
    numero_cuota: int
    cuotas_total: int
    monto_esperado: str
    fecha_vencimiento: date
    atrasada: bool
    dias: int


def _fila_a_response(fila: CuotaProxima, cliente_nombre: str) -> ProximaCuotaResponse:
    return ProximaCuotaResponse(
        credito_id=fila.credito_id,
        cliente_id=fila.cliente_id,
        cliente_nombre=cliente_nombre,
        numero_cuota=fila.numero_cuota,
        cuotas_total=fila.cuotas_total,
        monto_esperado=str(fila.monto_esperado),
        fecha_vencimiento=fila.fecha_vencimiento,
        atrasada=fila.atrasada,
        dias=fila.dias,
    )


@router.get("/proximas-cuotas", response_model=list[ProximaCuotaResponse])
def obtener_proximas_cuotas(
    dias: int = Query(default=_VENTANA_CORTA_DIAS, ge=1, le=_DIAS_VENTANA_MAXIMO),
    credito_repo: CreditoRepository = Depends(get_credito_repository),
    cliente_repo: ClienteRepository = Depends(get_cliente_repository),
    usuario: Usuario = Depends(get_current_usuario),
) -> list[ProximaCuotaResponse]:
    """Cuotas atrasadas/próximas del portafolio completo, como filas
    concretas en vez de los conteos de `GET /tablero/` (Historia 11, Home) --
    reutiliza la misma clasificación atrasada/próxima de Historia 9 (Code Map:
    no reimplementa una segunda versión, posiblemente divergente). Sin
    excepciones de dominio nuevas: un portafolio vacío es un 200 con lista
    vacía, nunca un error.
    """
    caso_uso = ObtenerProximasCuotas(credito_repo)
    filas = caso_uso.ejecutar(dias)

    # Join a Cliente.nombre_apellidos (Code Map: ClienteRepository, no un
    # nuevo método de CreditoRepository) -- cacheado por cliente_id porque
    # varias filas pueden compartir el mismo Cliente (varios créditos suyos
    # próximos a vencer a la vez).
    nombres_por_cliente: dict[int, str] = {}
    respuesta: list[ProximaCuotaResponse] = []
    for fila in filas:
        if fila.cliente_id not in nombres_por_cliente:
            cliente = cliente_repo.get_by_id(fila.cliente_id)
            nombres_por_cliente[fila.cliente_id] = cliente.nombre_apellidos if cliente is not None else ""
        respuesta.append(_fila_a_response(fila, nombres_por_cliente[fila.cliente_id]))

    return respuesta
